"""Aktör izleme: resmî RSS + GDELT → haber → FinBERT → sınıflandırma → olay → motor.

    python -m ml.pipeline.actor_watch [--kuru] [--saat 2]

Her kaynak `durum.kaynak` içinde çalışır; bozuk kaynak atlanır. Yalnızca başlık, özet ve
bağlantı saklanır (tam metin çekilmez). Önemli haber = aktör + tür + |duygu| >= eşik.
Bildirim yalnızca bildirim_log'a yazılır (gönderim Faz 5); --kuru ile kuru_calistirma=true.
Çıkış kodu: tüm kaynaklar başarısızsa 1, aksi halde 0.
"""

from __future__ import annotations

import argparse
import calendar
import logging
import os
import time
from collections import defaultdict
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import feedparser
import psycopg

from ml.common import durum
from ml.common.ayarlar import yukle
from ml.common.db import baglan
from ml.common.http import oturum
from ml.common.zaman import TSI
from ml.events import duygu
from ml.events.classifier import aktor_bul, olay_aktoru, tur_bul
from ml.events.event_engine import etkili_tarih
from ml.events.olay_isle import Baglam, baglam_yukle, olay_isle
from ml.features.calendar_align import tr_is_gunleri

log = logging.getLogger("gram_altin")

GDELT_DIL = {"english": "en", "turkish": "tr"}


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
    for deneme in range(3):
        r = http.get(ayar["url"], params=params, timeout=60)
        if r.status_code == 200 and r.text.lstrip().startswith(("{", "[")):
            veri = r.json()
            break
        if r.status_code == 200 and not r.text.strip():
            veri = {}  # sonuç yok
            break
        log.warning("GDELT %s: yanıt %s, bekleniyor", grup["ad"], r.status_code)
        time.sleep(ayar["bekleme_sn"] * (deneme + 1))
    if veri is None:
        raise RuntimeError("GDELT geçerli yanıt vermedi (hız sınırı?)")
    sonuc = []
    for a in veri.get("articles", []):
        try:
            z = datetime.strptime(a["seendate"], "%Y%m%dT%H%M%SZ").replace(tzinfo=UTC)
        except (KeyError, ValueError):
            continue
        baslik = (a.get("title") or "").strip()
        if baslik:
            dil = GDELT_DIL.get((a.get("language") or "").lower())
            sonuc.append(Haber(ayar["kaynak"], baslik, None, a.get("url"), z, dil))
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
) -> Baglam | None:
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


# --------------------------------------------------------------------------- CLI


def calistir(saat: float, kuru: bool) -> tuple[durum.KaynakDurumu, dict[str, Sayac]]:
    kd = durum.KaynakDurumu()
    sayaclar: dict[str, Sayac] = defaultdict(Sayac)
    kay = yukle("kaynaklar")
    http = oturum(deneme=3)
    baglam: Baglam | None = None
    timespan = f"{max(1, int(-(-saat // 1)))}h"
    with baglan() as conn:
        for k in kay["rss"]:
            ad = f"rss/{k['ad']}"
            with kd.kaynak(ad):
                h = rss_cek(k, http)
                baglam = haberleri_isle(conn, h, kuru, saat, sayaclar[ad], baglam)
                conn.commit()
            if kd.durumlar.get(ad) == durum.ATLANDI:
                conn.rollback()
        g = kay["gdelt"]
        for i, grup in enumerate(g["gruplar"]):
            ad = f"gdelt/{grup['ad']}"
            if i:
                time.sleep(g["bekleme_sn"])
            with kd.kaynak(ad):
                h = gdelt_cek(grup, g, http, timespan)
                baglam = haberleri_isle(conn, h, kuru, saat, sayaclar[ad], baglam)
                conn.commit()
            if kd.durumlar.get(ad) == durum.ATLANDI:
                conn.rollback()
    return kd, sayaclar


def ozet_yaz(kd: durum.KaynakDurumu, sayaclar: dict[str, Sayac], saat: float, kuru: bool) -> str:
    sat = [
        f"### Aktör izleme (son {saat:g} saat, kuru={kuru})",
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


def main() -> int:
    durum.gunluk_ayarla()
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--kuru", action="store_true", help="bildirimleri kuru_calistirma=true yaz")
    ap.add_argument("--saat", type=float, default=2.0, help="son kaç saatin haberleri")
    a = ap.parse_args()
    kuru = a.kuru or bool(yukle("esikler")["bildirim"]["kuru_calistirma"])
    kd, sayaclar = calistir(a.saat, kuru)
    metin = ozet_yaz(kd, sayaclar, a.saat, kuru)
    print(metin)
    dosya = os.environ.get("GITHUB_STEP_SUMMARY")
    if dosya:
        with open(dosya, "a", encoding="utf-8") as f:
            f.write(metin + "\n")
    return 1 if kd.hepsi_basarisiz else 0


if __name__ == "__main__":
    raise SystemExit(main())
