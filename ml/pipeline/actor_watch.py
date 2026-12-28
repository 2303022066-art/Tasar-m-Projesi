"""Aktör izleme: resmî RSS + GDELT GKG → haber → FinBERT → sınıflandırma → olay → motor.

    python -m ml.pipeline.actor_watch [--kuru] [--saat 2] [--gdelt otomatik|her|yok]

Her kaynak `durum.kaynak` içinde çalışır; bozuk kaynak atlanır. Yalnızca başlık, özet ve
bağlantı saklanır (tam metin çekilmez). Önemli haber = aktör + tür + |duygu| >= eşik.
Bildirim bildirim_log'a yazılır; kuru değilse çalışma sonunda ml.notify.fcm ile gönderilir
(giden kutusu). --kuru ile kuru_calistirma=true ve gönderim yok.
RSS ve GDELT her çalışmada (iş akışı --gdelt her). GDELT, arama API'si (DOC API) yerine
her 15 dakikada yayımlanan GKG ham dosyalarından okunur: DOC API GitHub Actions'ın paylaşılan
IP'lerinden her denemede 429 verdi (2026-12-18/19); düz dosya indirmesinde istek sınırı yok.
Ayrıntı: gkg_* fonksiyonları ve kaynaklar.yaml › gdelt.
TCMB PPK takvim tetikleyicisi: TCMB'nin PPK RSS akışı güncellenmiyor (son kayıt 2025-12).
Takvimdeki PPK toplantısının saati geçtiyse ve o gün için ne PPK haberi ne de karar olayı
varsa, takvimdeki resmî kayıttan bir karar adayı (haber.kaynak = rss:tcmb_ppk) oluşturulur;
yönü yine EVDS belirler.
İSTİSNA (resmî karar): TCMB PPK kararı haberleri (kaynaklar.yaml `tcmb_ppk_karari: true`) duygu
eşiğinden MUAF önemli sayılır; tür başlıktan değil EVDS serisinden belirlenir
(ml/events/tcmb_karar). Takvimdeki toplantıdan hemen sonra gelen Fed faiz kararı haberleri de
muaftır (olay_isle.resmi_karar_mi): "Fed holds rates" nötr puan alır ama önemlidir.
Çıkış kodu: tüm kaynaklar başarısızsa 1, aksi halde 0.
"""

from __future__ import annotations

import argparse
import calendar
import html
import io
import logging
import os
import re
import zipfile
from collections import defaultdict
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from functools import cache
from pathlib import Path
from zoneinfo import ZoneInfo

import feedparser
import pandas as pd
import psycopg
import requests

from ml.common import durum
from ml.common.ayarlar import KOK, yukle
from ml.common.db import baglan
from ml.common.http import oturum
from ml.common.zaman import TSI
from ml.events import duygu, son_dakika, tcmb_karar
from ml.events.classifier import aktor_bul, kucuk, olay_aktoru, tur_bul
from ml.events.event_engine import etkili_tarih
from ml.events.olay_isle import Baglam, baglam_yukle, olay_isle, resmi_karar_mi
from ml.features.calendar_align import tr_is_gunleri

log = logging.getLogger("gram_altin")

PPK_KAYNAK = (
    "rss:tcmb_ppk"  # kaynaklar.yaml'da tcmb_ppk_karari: true olan kaynağın haber.kaynak değeri
)
GDELT_MODLARI = ("otomatik", "her", "yok")
GKG_ADIM = timedelta(minutes=15)
GKG_SUTUN = 27  # GKG 2.1 satırındaki sütun sayısı
GKG_DURUM_GUN = 2  # durum dosyasında tutulan işlenmiş dosya adları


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


@cache
def _ekonomi_deseni(kelimeler: tuple[str, ...]) -> re.Pattern[str]:
    """Başlıkta ekonomi bağlamı: kaynaklar.yaml'daki düzenli ifadeler, kelime başında."""
    return re.compile(r"(?<!\w)(?:" + "|".join(kelimeler) + ")")


def konu_haberi_mi(baslik: str, ayar: dict) -> bool:
    """Aktör geçmese de altın/kur/enflasyon haberi mi? (kaynaklar.yaml › gdelt › konu_*)"""
    kelimeler = tuple(ayar.get("konu_kelimeleri") or ())
    if not kelimeler:
        return False
    # Türkçe küçük harf "I"yı "ı" yapar; İngilizce başlıklar için lower() de denenir.
    metinler = (kucuk(baslik), baslik.lower())
    haric = tuple(ayar.get("konu_haric_kelimeleri") or ())
    if haric and any(_ekonomi_deseni(haric).search(m) for m in metinler):
        return False
    return any(_ekonomi_deseni(kelimeler).search(m) for m in metinler)


def gkg_zamanlari(simdi: datetime, pencere_saat: float) -> list[datetime]:
    """Penceredeki GKG dosya zamanları (15 dakikalık sınırlar), eskiden yeniye."""
    u = simdi.astimezone(UTC).replace(second=0, microsecond=0)
    son = u - timedelta(minutes=u.minute % 15)
    adet = max(1, int(pencere_saat * 4))
    return [son - GKG_ADIM * k for k in range(adet - 1, -1, -1)]


def gkg_dosya_adi(onek: str, t: datetime) -> str:
    return f"{t:%Y%m%d%H%M%S}.{onek}gkg.csv.zip"


def gkg_durum_oku(yol: Path) -> set[str]:
    try:
        return {x.strip() for x in yol.read_text(encoding="utf-8").splitlines() if x.strip()}
    except FileNotFoundError:
        return set()


def gkg_durum_yaz(yol: Path, adlar: set[str], simdi: datetime) -> None:
    """Son GKG_DURUM_GUN günün dosya adlarını yazar (dosya büyümesin)."""
    alt = f"{simdi.astimezone(UTC) - timedelta(days=GKG_DURUM_GUN):%Y%m%d%H%M%S}"
    yol.parent.mkdir(parents=True, exist_ok=True)
    yol.write_text("\n".join(sorted(a for a in adlar if a[:14] >= alt)) + "\n", encoding="utf-8")


def _gkg_zamani(satir: list[str], simdi: datetime) -> datetime | None:
    """Kesin yayın zamanı (V2.1 Extras) varsa o, yoksa GDELT'in gördüğü an (DATE sütunu)."""
    m = re.search(r"<PAGE_PRECISEPUBTIMESTAMP>(\d{14})</PAGE_PRECISEPUBTIMESTAMP>", satir[26])
    for ham in ([m.group(1)] if m else []) + [satir[1]]:
        try:
            z = datetime.strptime(ham, "%Y%m%d%H%M%S").replace(tzinfo=UTC)
        except ValueError:
            continue
        if z <= simdi:
            return z
    return None


def gkg_satirlari(metin: str, akis: dict, ayar: dict, simdi: datetime) -> list[Haber]:
    """Bir GKG dosyasının metninden haberler (ağ yok; test edilebilir).

    Süzgeç: (1) dil (İngilizce akış: en; çeviri akışı: yalnızca ayar'daki kaynak dilleri),
    (2) BAŞLIKTA izlenen bir aktör ya da konu (konu_haberi_mi),
    (3) ekonomi_kelimesi_gereken aktörlerde başlıkta ekonomi bağlamı
    (aksi halde Trump'ın her siyasi haberi düşer), (4) aynı başlık bir kez.
    """
    gereken = set(ayar.get("ekonomi_kelimesi_gereken_aktorler", []))
    desen = _ekonomi_deseni(tuple(ayar["ekonomi_kelimeleri"]))
    sonuc: list[Haber] = []
    gorulen: set[str] = set()
    for ham in metin.split("\n"):
        s = ham.split("\t")
        if len(s) < GKG_SUTUN:
            continue
        dil = akis.get("dil")
        if dil is None:
            m = re.search(r"srclc:(\w+)", s[25])
            dil = akis.get("diller", {}).get(m.group(1)) if m else None
        if dil is None:
            continue
        m = re.search(r"<PAGE_TITLE>(.*?)</PAGE_TITLE>", s[26])
        baslik = " ".join(html.unescape(m.group(1)).split()) if m else ""
        if not baslik:
            continue
        aktor = aktor_bul(baslik)
        if aktor is None and not konu_haberi_mi(baslik, ayar):
            continue
        # Türkçe küçük harf "I"yı "ı" yapar ("Inflation" → "ınflation"); İngilizce için lower().
        if aktor in gereken and not (desen.search(kucuk(baslik)) or desen.search(baslik.lower())):
            continue
        anahtar = kucuk(baslik)
        z = _gkg_zamani(s, simdi)
        if z is None or anahtar in gorulen:
            continue
        gorulen.add(anahtar)
        url = s[4] if s[4].startswith(("http://", "https://")) else None
        sonuc.append(Haber(ayar["kaynak"], baslik, None, url, z, dil))
    return sonuc


def gkg_cek(
    ayar: dict,
    http,
    simdi: datetime,
    islenen: set[str],
    sinyaller: dict[str, son_dakika.Sinyal] | None = None,
) -> tuple[list[Haber], list[str], dict[str, int]]:
    """Penceredeki işlenmemiş GKG dosyalarını indirir. 404 = henüz yayımlanmadı (sonra denenir).

    Döner: (haberler, başarıyla okunan dosya adları, istatistik). Hiçbir dosya okunamadıysa ve
    hata alındıysa RuntimeError (kaynak atlandı sayılır).
    sinyaller verilirse İngilizce dosyalardaki saldırı başlıkları dosya damgasıyla eklenir.
    """
    ist = {"indirilen": 0, "atlanan": 0, "henuz_yok": 0, "hata": 0}
    haberler: list[Haber] = []
    okunan: list[str] = []
    for akis in ayar["akislar"]:
        for t in gkg_zamanlari(simdi, ayar["pencere_saat"]):
            ad = gkg_dosya_adi(akis["onek"], t)
            if ad in islenen:
                ist["atlanan"] += 1
                continue
            try:
                r = http.get(ayar["url_koku"] + ad, timeout=(10, 60))
            except requests.RequestException as e:
                ist["hata"] += 1
                log.warning("GKG %s: %s", ad, type(e).__name__)
                continue
            if r.status_code == 404:
                ist["henuz_yok"] += 1
                continue
            if r.status_code != 200:
                ist["hata"] += 1
                log.warning("GKG %s: HTTP %s", ad, r.status_code)
                continue
            try:
                with zipfile.ZipFile(io.BytesIO(r.content)) as z:
                    metin = z.read(z.namelist()[0]).decode("utf-8", "replace")
            except (zipfile.BadZipFile, IndexError):
                ist["hata"] += 1
                log.warning("GKG %s: bozuk zip", ad)
                continue
            ist["indirilen"] += 1
            okunan.append(ad)
            haberler.extend(gkg_satirlari(metin, akis, ayar, simdi))
            if sinyaller is not None and akis.get("dil") == "en":
                sinyaller[ad[:14]] = son_dakika.sinyal_topla(son_dakika.gkg_basliklari(metin))
    if ist["hata"] and not ist["indirilen"] and not ist["atlanan"]:
        raise RuntimeError(f"GDELT GKG dosyalarının hiçbiri okunamadı ({ist})")
    tekil: dict[str, Haber] = {}
    for h in sorted(haberler, key=lambda x: x.yayin_zamani):
        tekil.setdefault(kucuk(h.baslik), h)  # farklı dosyalardaki kopyalar: en eskisi kalır
    # Konu haberleri çok olabilir: yalnızca en yeni `konu_en_fazla` tanesi kalır.
    hepsi = list(tekil.values())
    konu = [h for h in hepsi if aktor_bul(h.baslik) is None]
    fazla = max(0, len(konu) - int(ayar.get("konu_en_fazla", len(konu))))
    atilan = {id(h) for h in konu[:fazla]}
    return [h for h in hepsi if id(h) not in atilan], okunan, ist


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
            # Aynı kaynaktan aynı başlık 2 gün içinde bir kez (GDELT'te bir haber onlarca
            # sitede farklı yayın zamanıyla görünür).
            cur.execute(
                "INSERT INTO haber (kaynak, baslik, ozet, url, dil, yayin_zamani) "
                "SELECT %s, %s, %s, %s, %s, %s WHERE NOT EXISTS (SELECT 1 FROM haber "
                "WHERE kaynak = %s AND baslik = %s "
                "AND yayin_zamani > %s::timestamptz - interval '2 days') "
                "ON CONFLICT (kaynak, baslik, yayin_zamani) DO NOTHING RETURNING id",
                (
                    h.kaynak,
                    h.baslik,
                    h.ozet,
                    h.url,
                    h.dil,
                    h.yayin_zamani,
                    h.kaynak,
                    h.baslik,
                    h.yayin_zamani,
                ),
            )
            r = cur.fetchone()
            if r:
                yeni.append((r[0], h))
    sayac.yeni += len(yeni)
    if not yeni:
        return baglam

    # FinBERT yalnızca İngilizce bilir; Türkçe başlıkların hepsine "nötr" diyordu (28.12.2026:
    # 171/171). Anlamsız etiket yerine Türkçe haberde duygu boş bırakılır.
    puanli = [(i, h) for i, h in yeni if h.dil != "tr"]
    skorlar = dict(
        zip(
            (i for i, _ in puanli),
            duygu.skorla([duygu.metin_hazirla(h.baslik, h.ozet) for _, h in puanli]),
            strict=True,
        )
    )
    for haber_id, h in yeni:
        skor, etiket = skorlar.get(haber_id, (None, None))
        metin = duygu.metin_hazirla(h.baslik, h.ozet)
        if ppk:
            a_kod, t_kod, onemli = "tcmb", None, False
        else:
            a_kod = aktor_bul(metin)
            t_kod = tur_bul(metin, a_kod)
            onemli = bool(a_kod and t_kod) and (
                (skor is not None and abs(skor) >= esik)
                or resmi_karar_mi(conn, t_kod, olay_aktoru(t_kod, a_kod), h.yayin_zamani)
            )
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


def son_dakika_isle(
    g: dict, http, sd: son_dakika.Durum, kuru: bool, sayac: Sayac, simdi: datetime
) -> None:
    """Yeni ve yaygın bir saldırı haberi varsa olay + bildirim kaydı (ml.events.son_dakika)."""

    def dosya_oku(t: datetime) -> str | None:
        try:
            r = http.get(g["url_koku"] + gkg_dosya_adi("", t), timeout=(10, 60))
            if r.status_code != 200:
                return None
            with zipfile.ZipFile(io.BytesIO(r.content)) as z:
                return z.read(z.namelist()[0]).decode("utf-8", "replace")
        except (requests.RequestException, zipfile.BadZipFile, IndexError):
            return None

    for gelisme in son_dakika.yeni_gelismeler(sd, simdi, dosya_oku):
        with baglan() as conn:
            yazildi = son_dakika.kaydet(conn, gelisme, simdi, kuru)
            conn.commit()
        sayac.cekilen += len(gelisme.siteler)
        sayac.bildirim += int(yazildi)
        sd.eski_konu[gelisme.ulke] = f"{simdi.astimezone(UTC):%Y%m%d%H%M%S}"
        log.info(
            "Son dakika: %s, %d farklı başlık, %d site, bildirim=%s",
            gelisme.ulke,
            gelisme.farkli_baslik,
            len(gelisme.siteler),
            yazildi,
        )


# --------------------------------------------------------------------------- CLI


def calistir(
    saat: float, kuru: bool, gdelt_modu: str = "otomatik"
) -> tuple[durum.KaynakDurumu, dict[str, Sayac], str]:
    kd = durum.KaynakDurumu()
    sayaclar: dict[str, Sayac] = defaultdict(Sayac)
    kay = yukle("kaynaklar")
    http = oturum(deneme=3)
    baglam: Baglam | None = None
    gdelt_var, gdelt_not = gdelt_calissin_mi(gdelt_modu, datetime.now(UTC))
    log.info("GDELT modu: %s", gdelt_not)
    # Bağlantı kaynak başına açılır ve web isteği SÜRERKEN tutulmaz: yavaş/erişilemeyen bir
    # kaynak (TCMB sitesi, GDELT 429 beklemeleri) dakikalarca sürebilir; Neon boşta kalan
    # bağlantıyı bu sürede kapatıyor ("AdminShutdown"), tek bağlantı tüm taramayı düşürüyordu.
    for k in kay["rss"]:
        ad = f"rss/{k['ad']}"
        with kd.kaynak(ad):
            h = rss_cek(k, http)
            with baglan() as conn:
                baglam = haberleri_isle(
                    conn, h, kuru, saat, sayaclar[ad], baglam, ppk=bool(k.get("tcmb_ppk_karari"))
                )
                conn.commit()
    ad = "tcmb_karar/takvim"
    with kd.kaynak(ad):
        with baglan() as conn:
            h = takvim_ppk_haberleri(conn, datetime.now(UTC))
            pencere_saat = 24.0 * (tcmb_karar.PENCERE_GUN + 1)
            baglam = haberleri_isle(conn, h, kuru, pencere_saat, sayaclar[ad], baglam, ppk=True)
            conn.commit()
    ad = "tcmb_karar/evds"
    with kd.kaynak(ad):
        with baglan() as conn:
            baglam = tcmb_yeniden_dene(conn, kuru, sayaclar[ad], baglam)
            conn.commit()
    if gdelt_var:
        g = kay["gdelt"]
        durum_yolu = KOK / g["durum_dosyasi"]
        islenen = gkg_durum_oku(durum_yolu)
        sd_yolu = KOK / g["son_dakika_dosyasi"]
        sd = son_dakika.Durum.oku(sd_yolu)
        ad = "gdelt/gkg"
        with kd.kaynak(ad):
            h, okunan, ist = gkg_cek(g, http, datetime.now(UTC), islenen, sd.dosyalar)
            gdelt_not += f" | GKG: {ist}, uygun başlık {len(h)}"
            log.info("GDELT GKG: %s, uygun başlık %d", ist, len(h))
            with baglan() as conn:
                baglam = haberleri_isle(conn, h, kuru, saat, sayaclar[ad], baglam)
                conn.commit()
            # Yalnızca veri tabanına işlendikten sonra "işlendi" sayılır (hata → sonra yeniden).
            gkg_durum_yaz(durum_yolu, islenen | set(okunan), datetime.now(UTC))
        if son_dakika.ayar()["aktif"]:
            ad = "gdelt/son_dakika"
            with kd.kaynak(ad):
                son_dakika_isle(g, http, sd, kuru, sayaclar[ad], datetime.now(UTC))
        sd.yaz(sd_yolu, datetime.now(UTC))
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
