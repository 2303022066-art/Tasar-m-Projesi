"""Olay işleme: katalogdan benzer olay motoru → motor_sonucu, etki_yorumu, bildirim kaydı.

    python -m ml.events.olay_isle --hepsi [--kuru]

* Canlı olay: etkili_tarih son fiyat gününün ötesinde olabilir. Fiyat serisinin indeksi
  gelecekteki TR iş günleriyle (NaN değerli) uzatılır; motor yalnızca gerçekleşmiş getirileri
  (NaN olmayan) kullanır, bu yüzden sızıntı olmaz.
* Bildirim: yalnızca `onemli` olaylar (canlı) için `bildirim_log`'a yazılır. Gönderim burada
  yapılmaz: commit'ten sonra ml.notify.fcm giden kutusu gönderir. Katalog (geçmiş)
  olaylarda bildirim kaydı asla yazılmaz.
* Bildirim iki yoldan tetiklenir: (1) motor kuralı (yon_orani eşikleri), (2) takvimde yeri olan
  resmî faiz kararı (`resmi_karar_mi`), orandan bağımsız.
* Model olasılığına bağlı bildirimler esikler.yaml `bildirim.model_olasilik_bildirimi`
  bayrağıyla kapalıdır; bu modül yalnızca olay motoru bildirimi üretir.
* Bu modül commit YAPMAZ; işlem sahibi çağırandır.
"""

from __future__ import annotations

import argparse
import logging
from dataclasses import dataclass
from datetime import datetime, timedelta

import numpy as np
import pandas as pd
import psycopg
from psycopg.types.json import Jsonb

from ml.common import durum
from ml.common.ayarlar import yukle
from ml.common.db import baglan, sorgu_df
from ml.events import saldiri
from ml.events.event_engine import MotorAyar, bildirim_gerekli, motor
from ml.events.templates import bildirim_metni, etki_yorumu, saldiri_yorumu
from ml.features.calendar_align import tr_is_gunleri

log = logging.getLogger("gram_altin")

GRAM = "XAUTRY"
GELECEK_GUN = 30  # son bilinen tarihten sonra uzatılacak takvim günü (iş günü ayıklanır)


@dataclass
class Baglam:
    """Motor girdileri: katalog, uzatılmış fiyat serisi, kanal paneli, tür→üst tür."""

    katalog: pd.DataFrame
    fiyat: pd.Series
    kanal: pd.DataFrame | None
    turler: dict[str, str]
    ayar: MotorAyar


def fiyat_indeksi_uzat(fiyat: pd.Series, en_az_tarih: pd.Timestamp | None = None) -> pd.Series:
    """Fiyatı eksiksiz TR iş günü takvimine oturtur; gelecek günler NaN.

    Geçmişteki tek tük eksik günler son değerle doldurulur (as-of); son gerçek
    kapanıştan sonrası NaN kalır.
    """
    fiyat = fiyat.dropna().sort_index()
    son = fiyat.index[-1]
    hedef = max(son, en_az_tarih) if en_az_tarih is not None else son
    takvim = tr_is_gunleri(fiyat.index[0], hedef + pd.Timedelta(days=GELECEK_GUN))
    tam = fiyat.reindex(takvim)
    tam.loc[tam.index <= son] = tam.loc[tam.index <= son].ffill()
    return tam


def katalog_oku(conn: psycopg.Connection) -> pd.DataFrame:
    """Benzer olay havuzu: doğrulanmış katalog; haberden açılan olaylar hariç."""
    df = sorgu_df(
        conn,
        "SELECT o.id, t.kod AS tur_kod, a.kod AS aktor_kod, o.tarih, o.etkili_tarih, o.baslik "
        "FROM olay o JOIN olay_turu t ON t.id = o.tur_id LEFT JOIN aktor a ON a.id = o.aktor_id "
        "WHERE o.kaynak <> ALL(%(haric)s)",
        params={"haric": yukle("esikler")["olay_motoru"]["havuz_disi_kaynaklar"]},
        tarih_sutunlari=["tarih", "etkili_tarih"],
    )
    return df


def baglam_yukle(conn: psycopg.Connection) -> Baglam:
    from ml.features.build_features import db_gozlemleri, panel_kur

    katalog = katalog_oku(conn)
    f = sorgu_df(
        conn,
        "SELECT gf.tarih, gf.kapanis FROM gunluk_fiyat gf JOIN urun u ON u.id = gf.urun_id "
        "WHERE u.kod = %(u)s ORDER BY gf.tarih",
        params={"u": GRAM},
        tarih_sutunlari=["tarih"],
    )
    if f.empty:
        raise RuntimeError("gunluk_fiyat içinde XAUTRY yok")
    ham = f.set_index("tarih")["kapanis"].astype("float64")
    en_ileri = katalog["etkili_tarih"].max() if not katalog.empty else None
    fiyat = fiyat_indeksi_uzat(ham, en_ileri)

    kanal = None
    gozlemler, _ = db_gozlemleri(str(fiyat.index[0].date()))
    gerekli = {k: v for k, v in gozlemler.items() if k in ("ONS_USD", "USDTRY", "USDTRY_YF")}
    if "ONS_USD" in gerekli and ("USDTRY" in gerekli or "USDTRY_YF" in gerekli):
        panel = panel_kur(gerekli, fiyat.index)
        if {"ONS_USD", "USDTRY"} <= set(panel.columns):
            kanal = panel[["ONS_USD", "USDTRY"]]
    turler = {t["kod"]: t["ust_tur"] for t in yukle("olay_turleri")["olay_turleri"]}
    return Baglam(katalog, fiyat, kanal, turler, MotorAyar.yukle())


def motor_sonucu_bicimle(sonuc: dict) -> dict:
    """motor() çıktısından DB/API biçimi (openapi MotorSonucu listesi + benzer olaylar)."""
    return {
        "ufuklar": sonuc["ufuklar"],
        "benzer_olaylar": sonuc["benzer_olaylar"],
        "kullanilan_tur": sonuc["kullanilan_tur"],
    }


def taban_orani(fiyat: pd.Series, etkili: pd.Timestamp, en_az: int = 250) -> float | None:
    """Olaydan ÖNCEKİ bütün günlerde 1 günlük yükseliş oranı; geçmiş kısaysa None."""
    g = np.log(fiyat.loc[fiyat.index < etkili].dropna()).diff().dropna()
    return float((g > 0).mean()) if len(g) >= en_az else None


def resmi_karar_mi(
    conn: psycopg.Connection, tur_kod: str, aktor_kod: str | None, an: datetime | None
) -> bool:
    """Tür bir faiz kararı mı ve takvimde az önce gerçekleşmiş bir toplantısı var mı?

    Takvim şartı, "Fed faiz indirdi" diyen eski ya da yanlış sınıflanmış haberleri eler.
    """
    b = yukle("esikler")["bildirim"]
    if an is None or aktor_kod is None or tur_kod not in b["resmi_karar_turleri"]:
        return False
    with conn.cursor() as cur:
        cur.execute(
            "SELECT EXISTS (SELECT 1 FROM takvim t JOIN aktor a ON a.id = t.aktor_id "
            "WHERE a.kod = %s AND t.tip = 'toplanti' AND t.zaman BETWEEN %s AND %s)",
            (aktor_kod, an - timedelta(hours=b["resmi_karar_saat"]), an),
        )
        return bool(cur.fetchone()[0])


def _karar_bildirildi_mi(conn: psycopg.Connection, olay_id: int, aktor_kod: str) -> bool:
    """Aynı kurumun faiz kararı yakın zamanda başka bir olayla bildirildi mi?"""
    b = yukle("esikler")["bildirim"]
    with conn.cursor() as cur:
        cur.execute(
            "SELECT EXISTS (SELECT 1 FROM bildirim_log l JOIN olay o ON o.id = l.olay_id "
            "JOIN olay_turu t ON t.id = o.tur_id JOIN aktor a ON a.id = o.aktor_id "
            "WHERE a.kod = %s AND t.kod = ANY(%s) AND o.id <> %s "
            "AND l.gonderim_t > now() - make_interval(days => %s))",
            (aktor_kod, b["resmi_karar_turleri"], olay_id, b["resmi_karar_tekrar_gun"]),
        )
        return bool(cur.fetchone()[0])


def _etkili_konum(fiyat: pd.Series, etkili: pd.Timestamp) -> pd.Timestamp:
    """Etkili tarih takvimde değilse (tatil/hafta sonu) sonraki iş gününe al."""
    if etkili in fiyat.index:
        return etkili
    i = fiyat.index.searchsorted(etkili)
    if i >= len(fiyat.index):
        raise ValueError(f"etkili tarih fiyat takvimini aşıyor: {etkili.date()}")
    return fiyat.index[i]


def olay_isle(
    conn: psycopg.Connection,
    olay_id: int,
    kuru: bool,
    baglam: Baglam | None = None,
    bildirim: bool | None = None,
) -> dict:
    """Tek olayı işler. bildirim=None → olayın `onemli` alanına göre (katalog: False)."""
    bg = baglam or baglam_yukle(conn)
    with conn.cursor() as cur:
        cur.execute(
            "SELECT t.kod, a.kod, o.etkili_tarih, o.onemli, o.olay_zamani, o.kaynak, o.baslik "
            "FROM olay o "
            "JOIN olay_turu t ON t.id = o.tur_id LEFT JOIN aktor a ON a.id = o.aktor_id "
            "WHERE o.id = %s",
            (olay_id,),
        )
        satir = cur.fetchone()
    if satir is None:
        raise LookupError(f"olay yok: {olay_id}")
    tur_kod, aktor_kod, etkili_tarihi, onemli, olay_zamani, kaynak, baslik = satir
    etkili = _etkili_konum(bg.fiyat, pd.Timestamp(etkili_tarihi))
    sonuc = motor(
        bg.katalog,
        bg.fiyat,
        tur_kod,
        aktor_kod,
        etkili,
        bg.ayar,
        bg.turler,
        bg.kanal,
        haric_id=olay_id,
    )
    sonuc["tur_kod"] = tur_kod
    sonuc["taban_orani"] = taban_orani(bg.fiyat, etkili)
    yorum = etki_yorumu(tur_kod, sonuc)
    bicimli = motor_sonucu_bicimle(sonuc)
    if olay_zamani is not None and saldiri.saldiri_olayi_mi(tur_kod, kaynak, baslik):
        # Gerçek saldırı: gerilim endeksi günleri değil, geçmiş saldırılar esas alınır. Bildirimi
        # yalnızca son dakika kuralı yazar (aynı gelişme için ikinci bildirim gitmesin).
        bildirim = False
        d = saldiri.degerlendir(saldiri.seriler(conn), olay_zamani)
        if d is not None:
            yorum = saldiri_yorumu(d)
            bicimli = saldiri.motor_sonucu(d, bg.ayar.en_yakin, bg.ayar.min_ornek)
    with conn.cursor() as cur:
        cur.execute(
            "UPDATE olay SET motor_sonucu = %s, etki_yorumu = %s, guncelleme_t = now() "
            "WHERE id = %s",
            (Jsonb(bicimli), yorum, olay_id),
        )

    loglandi = False
    gonder = onemli if bildirim is None else bildirim
    if gonder and not bildirim_gerekli(sonuc, 1):
        h1 = next((u for u in sonuc["ufuklar"] if u["ufuk_gun"] == 1), None)
        gonder = (
            h1 is not None
            and h1["yeterli_veri"]
            and resmi_karar_mi(conn, tur_kod, aktor_kod, olay_zamani)
            and not _karar_bildirildi_mi(conn, olay_id, aktor_kod)
        )
    if gonder:
        mesaj = bildirim_metni(tur_kod, sonuc)
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO bildirim_log (olay_id, h, kuru_calistirma, mesaj, alici_sayisi) "
                "VALUES (%s, 1, %s, %s, 0) ON CONFLICT DO NOTHING RETURNING id",
                (olay_id, kuru, mesaj),
            )
            loglandi = cur.fetchone() is not None
        # Gönderim commit'ten sonra ml.notify.fcm (giden kutusu) ile yapılır.
    return {
        "olay_id": olay_id,
        "tur_kod": tur_kod,
        "etki_yorumu": yorum,
        "motor_sonucu": bicimli,
        "bildirim_loglandi": loglandi,
    }


def hepsini_isle(conn: psycopg.Connection, kuru: bool, yeniden: bool = False) -> dict:
    """motor_sonucu boş (yeniden=True ise TÜM) olayları işler; bildirim kaydı ASLA yazılmaz.

    Katalog değiştiğinde (yeni tür/kaynak eklendiğinde) eski sonuçlar bayatlar → --yeniden.
    """
    kosul = "" if yeniden else "WHERE motor_sonucu IS NULL "
    with conn.cursor() as cur:
        cur.execute(f"SELECT id FROM olay {kosul}ORDER BY etkili_tarih, id")
        idler = [r[0] for r in cur.fetchall()]
    if not idler:
        return {"islenen": 0, "hata": 0}
    bg = baglam_yukle(conn)
    ok = hata = 0
    for i in idler:
        try:
            with conn.transaction():
                olay_isle(conn, i, kuru, baglam=bg, bildirim=False)
            ok += 1
        except Exception as e:  # noqa: BLE001 — tek olay hatası toplu işi durdurmaz
            hata += 1
            log.error("Olay işlenemedi id=%s: %s: %s", i, type(e).__name__, e)
    return {"islenen": ok, "hata": hata}


def main() -> None:
    durum.gunluk_ayarla()
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--hepsi", action="store_true", help="motor_sonucu boş tüm olayları işle")
    ap.add_argument("--kuru", action="store_true")
    ap.add_argument(
        "--yeniden", action="store_true", help="dolu olanlar dahil hepsini yeniden hesapla"
    )
    args = ap.parse_args()
    if not args.hepsi:
        ap.error("--hepsi gerekli")
    with baglan() as conn:
        s = hepsini_isle(conn, args.kuru, yeniden=args.yeniden)
        conn.commit()
    log.info("Olay işleme: %s", s)


if __name__ == "__main__":
    main()
