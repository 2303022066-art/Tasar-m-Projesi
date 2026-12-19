"""Aktör izleme: resmî RSS + GDELT → haber → FinBERT → sınıflandırma → olay → motor.

    python -m ml.pipeline.actor_watch [--kuru] [--saat 2] [--gdelt otomatik|her|yok]

Her kaynak `durum.kaynak` içinde çalışır; bozuk kaynak atlanır. Yalnızca başlık, özet ve
bağlantı saklanır (tam metin çekilmez). Önemli haber = aktör + tür + |duygu| >= eşik.
Bildirim bildirim_log'a yazılır; kuru değilse çalışma sonunda ml.notify.fcm ile gönderilir
(giden kutusu). --kuru ile kuru_calistirma=true ve gönderim yok.
RSS her çalışmada; GDELT otomatik modda yalnızca UTC dakikası < 30 olan çalışmada (iş akışı
--gdelt her|yok ile tetikleyen cron'a göre seçer).
TCMB PPK takvim tetikleyicisi: TCMB'nin PPK RSS akışı güncellenmiyor (son kayıt 2025-12).
Takvimdeki PPK toplantısının saati geçtiyse ve o gün için ne PPK haberi ne de karar olayı
varsa, takvimdeki resmî kayıttan bir karar adayı (haber.kaynak = rss:tcmb_ppk) oluşturulur;
yönü yine EVDS belirler.
İSTİSNA (resmî karar): TCMB PPK kararı haberleri (kaynaklar.yaml `tcmb_ppk_karari: true`) duygu
eşiğinden MUAF önemli sayılır; tür başlıktan değil EVDS serisinden belirlenir
(ml/events/tcmb_karar).
Çıkış kodu: tüm kaynaklar başarısızsa 1, aksi halde 0.
"""

from __future__ import annotations

import argparse
import calendar
import logging
import os
import random
import time
from collections import defaultdict
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

import feedparser
import pandas as pd
import psycopg
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from ml.common import durum
from ml.common.ayarlar import yukle
from ml.common.db import baglan
from ml.common.http import oturum
from ml.common.zaman import TSI
from ml.events import duygu, tcmb_karar
from ml.events.classifier import aktor_bul, olay_aktoru, tur_bul
from ml.events.event_engine import etkili_tarih
from ml.events.olay_isle import Baglam, baglam_yukle, olay_isle
from ml.features.calendar_align import tr_is_gunleri

log = logging.getLogger("gram_altin")

GDELT_DIL = {"english": "en", "turkish": "tr"}
PPK_KAYNAK = (
    "rss:tcmb_ppk"  # kaynaklar.yaml'da tcmb_ppk_karari: true olan kaynağın haber.kaynak değeri
)
GDELT_MODLARI = ("otomatik", "her", "yok")
GDELT_429_BEKLEME_SN = 60


class GdeltHizSiniri(RuntimeError):
    """GDELT 429: bir kez beklendi, yine reddedildi → sorgu atlanır."""


def gdelt_calissin_mi(mod: str, simdi: datetime) -> tuple[bool, str]:
    """GDELT bu çalışmada çalışsın mı? otomatik: yalnızca UTC dakikası < 30 (saat başı çalışma)."""
    if mod == "her":
        return True, "her (zorla)"
    if mod == "yok":
        return False, "yok (zorla atla)"
    u = simdi.astimezone(UTC)
    if u.minute < 30:
        return True, f"otomatik: UTC dakika {u.minute} < 30 → GDELT çalışır"
    return False, f"otomatik: UTC dakika {u.minute} >= 30 → GDELT atlanır"


def gdelt_oturumu() -> requests.Session:
    """429 elle yönetilir (urllib3 429'da RetryError fırlatırdı); yalnızca 5xx otomatik denenir."""
    s = requests.Session()
    retry = Retry(total=2, backoff_factor=2, status_forcelist=(500, 502, 503, 504))
    s.mount("https://", HTTPAdapter(max_retries=retry))
    s.headers["User-Agent"] = oturum().headers["User-Agent"]
    return s


@dataclass(frozen=True)
class Haber:
    kaynak: str
    baslik: str
    ozet: str | None
    url: str | None
    yayin_zamani: datetime  # UTC
    dil: str | None


# --------------------------------------------------------------------------- çekim


def _giris_zamani(e, kaynak: dict) -> datetime | None:
    ham = e.get("published") or e.get("updated")
    if kaynak.get("zaman_bicimi") and ham:
        yerel = datetime.strptime(ham.strip(), kaynak["zaman_bicimi"])
        return yerel.replace(tzinfo=ZoneInfo(kaynak["zaman_dilimi"])).astimezone(UTC)
    t = e.get("published_parsed") or e.get("updated_parsed")
    return datetime.fromtimestamp(calendar.timegm(t), UTC) if t else None


def rss_cek(kaynak: dict, http) -> list[Haber]:
    r = http.get(kaynak["url"], timeout=30)
    r.raise_for_status()
    f = feedparser.parse(r.content)
    if f.bozo and not f.entries:
        raise ValueError(f"Geçerli bir RSS/Atom değil: {f.bozo_exception}")
    sonuc = []
    for e in f.entries:
        z = _giris_zamani(e, kaynak)
        baslik = (e.get("title") or "").strip()
        if not z or not baslik:
            continue
        sonuc.append(
            Haber(
                kaynak["kaynak"],
                baslik,
                (e.get("summary") or "").strip() or None,
                e.get("link"),
                z,
                kaynak.get("dil"),
            )
        )
    return sonuc


def gdelt_sorgusu(aktor_kodlar: list[str]) -> str:
    """Aktör anahtar kelimelerinden tek OR sorgusu (GDELT: <3 karakterli ifade geçersiz)."""
    aktorler = {a["kod"]: a for a in yukle("aktorler")["aktorler"]}
    ifadeler: list[str] = []
    for kod in aktor_kodlar:
        for kw in aktorler[kod]["anahtar_kelimeler"]:
            kw = kw.strip().replace('"', "")
            if len(kw) < 3 or not kw.isascii() and len(kw) < 4:
                continue
            ifade = f'"{kw}"' if " " in kw else kw
            if ifade not in ifadeler:
                ifadeler.append(ifade)
    return "(" + " OR ".join(ifadeler) + ")"


def gdelt_cek(grup: dict, ayar: dict, http, timespan: str) -> list[Haber]:
    params = {
        "query": gdelt_sorgusu(grup["aktorler"]),
        "mode": "artlist",
        "format": "json",
        "timespan": timespan,
        "maxrecords": ayar["maks_kayit"],
        "sort": "datedesc",
    }
    veri = None
    rate_denendi = False
    for deneme in range(3):
        r = http.get(ayar["url"], params=params, timeout=60)
        if r.status_code == 429:
            if rate_denendi:
                raise GdeltHizSiniri(f"GDELT {grup['ad']}: 429, yeniden denemede de reddedildi")
            rate_denendi = True
            log.warning("GDELT %s: 429, %d sn geri çekiliyor", grup["ad"], GDELT_429_BEKLEME_SN)
            time.sleep(GDELT_429_BEKLEME_SN)
            continue
        if r.status_code == 200 and r.text.lstrip().startswith(("{", "[")):
            veri = r.json()
            break
        if r.status_code == 200 and not r.text.strip():
            veri = {}  # sonuç yok
            break
        log.warning("GDELT %s: yanıt %s, bekleniyor", grup["ad"], r.status_code)
        time.sleep(ayar["bekleme_sn"] * (deneme + 1) + random.uniform(0, 3))
    if veri is None:
        raise RuntimeError("GDELT geçerli yanıt vermedi (hız sınırı?)")
    return gdelt_makaleleri(veri, ayar["kaynak"])


def gdelt_makaleleri(veri: dict, kaynak: str) -> list[Haber]:
    """GDELT eşleşmeyi makalenin tam metninde yapar; biz yalnızca başlığı saklarız.

    Bu yüzden yalnızca (1) İngilizce/Türkçe ve (2) BAŞLIĞINDA izlenen bir aktör geçen
    makaleler alınır; aksi halde ilgisiz haberler (ör. yalnızca metninde "Trump" geçen
    İspanyolca bir restoran haberi) veri tabanına ve uygulamaya düşer.
    """
    sonuc = []
    for a in veri.get("articles", []):
        try:
            z = datetime.strptime(a["seendate"], "%Y%m%dT%H%M%SZ").replace(tzinfo=UTC)
        except (KeyError, ValueError):
            continue
        baslik = (a.get("title") or "").strip()
        dil = GDELT_DIL.get((a.get("language") or "").lower())
        if not baslik or dil is None or aktor_bul(baslik) is None:
            continue
        sonuc.append(Haber(kaynak, baslik, None, a.get("url"), z, dil))
    return sonuc


# --------------------------------------------------------------------------- işleme


@dataclass
class Sayac:
    cekilen: int = 0
    yeni: int = 0
    onemli: int = 0
    olay: int = 0
    bildirim: int = 0


def _idler(conn: psycopg.Connection) -> tuple[dict[str, int], dict[str, int]]:
    with conn.cursor() as cur:
        cur.execute("SELECT kod, id FROM aktor")
        a = dict(cur.fetchall())
        cur.execute("SELECT kod, id FROM olay_turu")
        t = dict(cur.fetchall())
    return a, t


def haberleri_isle(
    conn: psycopg.Connection,
    haberler: list[Haber],
    kuru: bool,
    saat: float,
    sayac: Sayac,
    baglam: Baglam | None,
    ppk: bool = False,
) -> Baglam | None:
    """ppk=True: TCMB PPK karar kaynağı → aktör tcmb; tür/önemli EVDS ile sonra belirlenir."""
    simdi = datetime.now(UTC)
    alt = simdi - timedelta(hours=saat)
    sayac.cekilen += len(haberler)
    taze = [h for h in haberler if alt <= h.yayin_zamani <= simdi]
    aktor_id, tur_id = _idler(conn)
    esik = yukle("esikler")["onem_filtresi"]["duygu_mutlak_esik"]

    yeni: list[tuple[int, Haber]] = []
    with conn.cursor() as cur:
        for h in taze:
            cur.execute(
                "INSERT INTO haber (kaynak, baslik, ozet, url, dil, yayin_zamani) "
                "VALUES (%s, %s, %s, %s, %s, %s) "
                "ON CONFLICT (kaynak, baslik, yayin_zamani) DO NOTHING RETURNING id",
                (h.kaynak, h.baslik, h.ozet, h.url, h.dil, h.yayin_zamani),
            )
            r = cur.fetchone()
            if r:
                yeni.append((r[0], h))
    sayac.yeni += len(yeni)
    if not yeni:
        return baglam

    skorlar = duygu.skorla([duygu.metin_hazirla(h.baslik, h.ozet) for _, h in yeni])
    for (haber_id, h), (skor, etiket) in zip(yeni, skorlar, strict=True):
        metin = duygu.metin_hazirla(h.baslik, h.ozet)
        if ppk:
            a_kod, t_kod, onemli = "tcmb", None, False
        else:
            a_kod = aktor_bul(metin)
            t_kod = tur_bul(metin, a_kod)
            onemli = bool(a_kod and t_kod and abs(skor) >= esik)
        olay_id = None
        if onemli:
            sayac.onemli += 1
            o_aktor = olay_aktoru(t_kod, a_kod)
            olay_id, yeni_olay = _olay_al(conn, h, t_kod, o_aktor, aktor_id, tur_id)
            if olay_id is not None and yeni_olay:
                sayac.olay += 1
                if baglam is None:
                    baglam = baglam_yukle(conn)
                try:
                    with conn.transaction():
                        s = olay_isle(conn, olay_id, kuru, baglam=baglam)
                    sayac.bildirim += int(s["bildirim_loglandi"])
                except Exception as e:  # noqa: BLE001
                    log.error("olay_isle hatası olay=%s: %s: %s", olay_id, type(e).__name__, e)
        with conn.cursor() as cur:
            cur.execute(
                "UPDATE haber SET duygu_skoru = %s, duygu_etiketi = %s, aktor_id = %s, "
                "tur_id = %s, olay_id = %s, onemli = %s WHERE id = %s",
                (skor, etiket, aktor_id.get(a_kod), tur_id.get(t_kod), olay_id, onemli, haber_id),
            )
    return baglam


def ppk_takvim_secimi(
    toplantilar: list[tuple[date, datetime, str, str | None]],
    haber_gunleri: set[date],
    olay_gunleri: set[date],
    simdi: datetime,
    gun: int = tcmb_karar.PENCERE_GUN,
) -> list[Haber]:
    """Saati geçmiş, son `gun` gündeki ve henüz haberi/olayı olmayan PPK toplantıları (saf).

    toplantilar: (tarih, zaman [tz-aware], başlık, kaynak_url).
    """
    alt = simdi - timedelta(days=gun)
    sonuc = []
    for tarih, zaman, baslik, url in toplantilar:
        if zaman is None or not (alt <= zaman <= simdi):
            continue
        if tarih in haber_gunleri or tarih in olay_gunleri:
            continue
        # Takvim URL'si yıllık sayfa; aynı yıl içindeki toplantılar tarih parçasıyla ayrılır.
        u = f"{url}#{tarih.isoformat()}" if url else None
        sonuc.append(Haber(PPK_KAYNAK, baslik, None, u, zaman.astimezone(UTC), "tr"))
    return sonuc


def takvim_ppk_haberleri(conn: psycopg.Connection, simdi: datetime) -> list[Haber]:
    alt = simdi - timedelta(days=tcmb_karar.PENCERE_GUN + 1)
    with conn.cursor() as cur:
        cur.execute(
            "SELECT t.tarih, t.zaman, t.baslik, t.kaynak_url FROM takvim t "
            "JOIN aktor a ON a.id = t.aktor_id "
            "WHERE a.kod = 'tcmb' AND t.tip = 'toplanti' AND t.baslik ILIKE '%%PPK%%' "
            "AND t.zaman BETWEEN %s AND %s",
            (alt, simdi),
        )
        toplantilar = cur.fetchall()
        if not toplantilar:
            return []
        cur.execute(
            "SELECT DISTINCT (yayin_zamani AT TIME ZONE 'Europe/Istanbul')::date FROM haber "
            "WHERE kaynak = %s AND yayin_zamani >= %s",
            (PPK_KAYNAK, alt - timedelta(days=1)),
        )
        haber_gunleri = {r[0] for r in cur.fetchall()}
        cur.execute(
            "SELECT DISTINCT o.tarih FROM olay o JOIN olay_turu tt ON tt.id = o.tur_id "
            "WHERE tt.kod LIKE 'tcmb_faiz_%%' AND o.tarih >= %s",
            (alt.date() - timedelta(days=1),),
        )
        olay_gunleri = {r[0] for r in cur.fetchall()}
    return ppk_takvim_secimi(toplantilar, haber_gunleri, olay_gunleri, simdi)


def _olay_al(
    conn: psycopg.Connection,
    h: Haber,
    tur_kod: str,
    aktor_kod: str | None,
    aktor_id: dict[str, int],
    tur_id: dict[str, int],
) -> tuple[int | None, bool]:
    """Aynı gün/aktör/tür olayı varsa onu döndürür (yeni değil), yoksa oluşturur."""
    if tur_kod not in tur_id or aktor_kod not in aktor_id:
        log.warning("Referans tablosunda yok (seed_reference?): %s / %s", tur_kod, aktor_kod)
        return None, False
    yerel = h.yayin_zamani.astimezone(TSI)
    gun = yerel.date()
    takvim = tr_is_gunleri(gun, gun + timedelta(days=15))
    etkili = etkili_tarih(h.yayin_zamani, takvim).date()
    with conn.cursor() as cur:
        cur.execute(
            "INSERT INTO olay (tur_id, aktor_id, tarih, olay_zamani, etkili_tarih, baslik, "
            "kaynak, kaynak_url, onemli) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, TRUE) "
            "ON CONFLICT ON CONSTRAINT uq_olay_gun_aktor_tur "
            "DO UPDATE SET guncelleme_t = now() RETURNING id, (xmax = 0)",
            (
                tur_id[tur_kod],
                aktor_id[aktor_kod],
                gun,
                h.yayin_zamani,
                etkili,
                h.baslik[:500],
                h.kaynak,
                h.url,
            ),
        )
        olay_id, yeni = cur.fetchone()
    return olay_id, bool(yeni)


def tcmb_yeniden_dene(
    conn: psycopg.Connection,
    kuru: bool,
    sayac: Sayac,
    baglam: Baglam | None,
    simdi: datetime | None = None,
) -> Baglam | None:
    """Son 3 günün tür'ü boş TCMB PPK haberlerini EVDS ile sınıflandır (her çalışmada).

    Resmî karar olduğu için duygu eşiği UYGULANMAZ: yön bulunursa onemli=true.
    EVDS henüz güncellenmediyse haber bir sonraki çalışmaya bırakılır.
    """
    simdi = simdi or datetime.now(UTC)
    with conn.cursor() as cur:
        cur.execute(
            "SELECT id, baslik, url, yayin_zamani, tur_id FROM haber "
            "WHERE kaynak = %s AND yayin_zamani >= %s",
            (PPK_KAYNAK, simdi - timedelta(days=tcmb_karar.PENCERE_GUN + 7)),
        )
        satirlar = cur.fetchall()
    df = pd.DataFrame(satirlar, columns=["id", "baslik", "url", "yayin_zamani", "tur_id"])
    if df.empty:
        return baglam
    df["yayin_zamani"] = pd.to_datetime(df["yayin_zamani"], utc=True)
    aday = tcmb_karar.ppk_adaylari(df, simdi)
    if aday.empty:
        return baglam
    ilk = aday["yayin_zamani"].min().astimezone(TSI).date()
    seri = tcmb_karar.politika_faizi(ilk - timedelta(days=10), simdi.astimezone(TSI).date())
    aktor_id, tur_id = _idler(conn)
    for _, r in aday.iterrows():
        yz = r["yayin_zamani"].to_pydatetime()
        gun = yz.astimezone(TSI).date()
        yon = tcmb_karar.karar_yonu(seri, gun)
        if yon is None:
            log.info("EVDS henüz güncellenmedi: TCMB karar haberi %s (%s)", r["id"], gun)
            continue
        degisim = tcmb_karar.karar_degisimi(seri, gun) or 0.0
        with conn.cursor() as cur:
            cur.execute(
                "SELECT o.baslik FROM olay o JOIN olay_turu t ON t.id = o.tur_id "
                "WHERE t.kod LIKE 'tcmb_faiz_%%' AND o.tarih < %s AND o.baslik ~ '%%[0-9]' "
                "ORDER BY o.tarih DESC LIMIT 1",
                (gun,),
            )
            onceki = cur.fetchone()
        seviye = tcmb_karar.seviye_cikar(onceki[0]) if onceki else None
        baslik = tcmb_karar.baslik_uret(yon, degisim, seviye)
        h = Haber("tcmb.gov.tr", baslik, None, r["url"], yz, "tr")
        olay_id, yeni_olay = _olay_al(conn, h, yon, "tcmb", aktor_id, tur_id)
        with conn.cursor() as cur:
            cur.execute(
                "UPDATE haber SET tur_id = %s, olay_id = %s, onemli = TRUE WHERE id = %s",
                (tur_id.get(yon), olay_id, int(r["id"])),
            )
        sayac.onemli += 1
        log.info("TCMB karar sınıflandı: haber %s → %s (Δ=%.2f puan)", r["id"], yon, degisim)
        if olay_id is not None and yeni_olay:
            sayac.olay += 1
            if baglam is None:
                baglam = baglam_yukle(conn)
            try:
                with conn.transaction():
                    s = olay_isle(conn, olay_id, kuru, baglam=baglam)
                sayac.bildirim += int(s["bildirim_loglandi"])
            except Exception as e:  # noqa: BLE001
                log.error("olay_isle hatası olay=%s: %s: %s", olay_id, type(e).__name__, e)
    return baglam


# --------------------------------------------------------------------------- CLI


def calistir(
    saat: float, kuru: bool, gdelt_modu: str = "otomatik"
) -> tuple[durum.KaynakDurumu, dict[str, Sayac], str]:
    kd = durum.KaynakDurumu()
    sayaclar: dict[str, Sayac] = defaultdict(Sayac)
    kay = yukle("kaynaklar")
    http = oturum(deneme=3)
    baglam: Baglam | None = None
    timespan = f"{max(1, int(-(-saat // 1)))}h"
    gdelt_var, gdelt_not = gdelt_calissin_mi(gdelt_modu, datetime.now(UTC))
    log.info("GDELT modu: %s", gdelt_not)
    with baglan() as conn:
        for k in kay["rss"]:
            ad = f"rss/{k['ad']}"
            with kd.kaynak(ad):
                h = rss_cek(k, http)
                baglam = haberleri_isle(
                    conn, h, kuru, saat, sayaclar[ad], baglam, ppk=bool(k.get("tcmb_ppk_karari"))
                )
                conn.commit()
            if kd.durumlar.get(ad) == durum.ATLANDI:
                conn.rollback()
        ad = "tcmb_karar/takvim"
        with kd.kaynak(ad):
            h = takvim_ppk_haberleri(conn, datetime.now(UTC))
            pencere_saat = 24.0 * (tcmb_karar.PENCERE_GUN + 1)
            baglam = haberleri_isle(conn, h, kuru, pencere_saat, sayaclar[ad], baglam, ppk=True)
            conn.commit()
        if kd.durumlar.get(ad) == durum.ATLANDI:
            conn.rollback()
        ad = "tcmb_karar/evds"
        with kd.kaynak(ad):
            baglam = tcmb_yeniden_dene(conn, kuru, sayaclar[ad], baglam)
            conn.commit()
        if kd.durumlar.get(ad) == durum.ATLANDI:
            conn.rollback()
        if gdelt_var:
            g = kay["gdelt"]
            gh = gdelt_oturumu()
            for i, grup in enumerate(g["gruplar"]):
                ad = f"gdelt/{grup['ad']}"
                if i:
                    time.sleep(g["bekleme_sn"] + random.uniform(0, 3))
                with kd.kaynak(ad):
                    h = gdelt_cek(grup, g, gh, timespan)
                    baglam = haberleri_isle(conn, h, kuru, saat, sayaclar[ad], baglam)
                    conn.commit()
                if kd.durumlar.get(ad) == durum.ATLANDI:
                    conn.rollback()
    return kd, sayaclar, gdelt_not


def ozet_yaz(
    kd: durum.KaynakDurumu,
    sayaclar: dict[str, Sayac],
    saat: float,
    kuru: bool,
    gdelt_notu: str = "",
) -> str:
    sat = [
        f"### Aktör izleme (son {saat:g} saat, kuru={kuru})",
        "",
        f"GDELT modu: {gdelt_notu}",
        "",
        "| Kaynak | Durum | Çekilen | Yeni | Önemli | Olay | Bildirim kaydı |",
        "|---|---|---:|---:|---:|---:|---:|",
    ]
    top = Sayac()
    for ad in sorted(kd.durumlar):
        s = sayaclar.get(ad, Sayac())
        sat.append(
            f"| {ad} | {kd.durumlar[ad]} | {s.cekilen} | {s.yeni} | {s.onemli} | {s.olay} | "
            f"{s.bildirim} |"
        )
        for alan in ("cekilen", "yeni", "onemli", "olay", "bildirim"):
            setattr(top, alan, getattr(top, alan) + getattr(s, alan))
    sat.append(
        f"| **Toplam** | | {top.cekilen} | {top.yeni} | {top.onemli} | {top.olay} | "
        f"{top.bildirim} |"
    )
    for ad, hata in sorted(kd.hatalar.items()):
        sat.append(f"\n- {ad}: {hata}")
    return "\n".join(sat)


def bildirimleri_gonder(kuru: bool) -> str:
    """Giden kutusu: commit edilmiş gerçek bildirim kayıtlarını FCM ile gönderir."""
    if kuru:
        return "FCM: kuru çalıştırma, gönderim yok"
    from ml.notify import fcm

    try:
        with baglan() as conn:
            ozet = fcm.gonder_calistir(conn, kuru=False)
            conn.commit()
    except Exception as e:  # noqa: BLE001 — gönderim hatası taramayı düşürmez
        log.error("FCM gönderimi başarısız: %s", type(e).__name__)
        return f"FCM: hata ({type(e).__name__})"
    return "FCM: servis hesabı yok, gönderim kapalı" if ozet is None else f"FCM: {ozet}"


def main() -> int:
    durum.gunluk_ayarla()
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--kuru", action="store_true", help="bildirimleri kuru_calistirma=true yaz")
    ap.add_argument("--saat", type=float, default=2.0, help="son kaç saatin haberleri")
    ap.add_argument(
        "--gdelt",
        choices=GDELT_MODLARI,
        default="otomatik",
        help="otomatik: yalnızca UTC dakikası <30 olan çalışmada; her: hep; yok: hiç",
    )
    a = ap.parse_args()
    kuru = a.kuru or bool(yukle("esikler")["bildirim"]["kuru_calistirma"])
    kd, sayaclar, gdelt_notu = calistir(a.saat, kuru, a.gdelt)
    metin = ozet_yaz(kd, sayaclar, a.saat, kuru, gdelt_notu)
    metin += "\n" + bildirimleri_gonder(kuru)
    print(metin)
    dosya = os.environ.get("GITHUB_STEP_SUMMARY")
    if dosya:
        with open(dosya, "a", encoding="utf-8") as f:
            f.write(metin + "\n")
    return 1 if kd.hepsi_basarisiz else 0


if __name__ == "__main__":
    raise SystemExit(main())
