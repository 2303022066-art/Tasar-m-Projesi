"""Gram altın (XAUTRY) türetimi: ons USD × USD/TRY ÷ 31,1035 → gunluk_fiyat.

TR iş günü takvimine as-of (yalnız geçmiş) hizalanır; geriye doldurma yoktur.
Kur: EVDS USDTRY (gözlemi ≤ 3 TR iş günü eski ise), aksi halde USDTRY_YF yedeği.
"""

from __future__ import annotations

import argparse
import logging
import sys
from datetime import date, timedelta

import numpy as np
import pandas as pd

from ml.common.ayarlar import gostergeler, yukle
from ml.common.db import baglan, fiyat_yaz
from ml.common.durum import KaynakDurumu, gunluk_ayarla
from ml.common.zaman import bugun_tsi
from ml.features.calendar_align import erisim_tarihi, hizala, tr_is_gunleri

log = logging.getLogger("gram_altin.gram")

URUN = "XAUTRY"
MAX_KUR_YASI_IS_GUNU = 3
OKUMA_GERI_GUN = 30
VARSAYILAN_BASLANGIC = date(2015, 1, 1)


def _gozlem_yasi(seri: pd.Series, takvim: pd.DatetimeIndex) -> pd.Series:
    """Her takvim gününde as-of değerin gözlem tarihinin TR iş günü cinsinden yaşı (NaN: yok)."""
    s = seri.dropna()
    if s.empty:
        return pd.Series(np.nan, index=takvim)
    idx = pd.DatetimeIndex(s.index).normalize()
    sira = pd.Series(idx.map(lambda d: d.toordinal()).to_numpy(dtype="float64"), index=idx)
    gozlem = hizala(sira, takvim, 0)
    takvim_ord = np.array([d.toordinal() for d in takvim])
    # gözlem gününden sonra, t dahil kaç iş günü geçti
    gecen = np.arange(1, len(takvim) + 1) - np.searchsorted(
        takvim_ord, gozlem.to_numpy(), side="right"
    )
    yas = pd.Series(gecen.astype("float64"), index=takvim)
    yas[gozlem.isna()] = np.nan
    return yas


def turet(
    ons: pd.Series,
    usdtry: pd.Series,
    usdtry_yf: pd.Series,
    takvim: pd.DatetimeIndex,
    bolen: float,
    max_yas: int = MAX_KUR_YASI_IS_GUNU,
    kur_gecikme: int = 0,
) -> pd.DataFrame:
    """Saf türetim. Dönüş: index=tarih, sütunlar deger, kaynak, yedek (bool).

    Ons veya kur bulunmayan günler çıktıda yer almaz (geriye doldurma yok).
    """
    # pandas 3: farklı zaman birimleri merge_asof'ta çakışır → hepsini ns'ye getir.
    takvim = takvim.as_unit("ns")
    ons, usdtry, usdtry_yf = (
        s.set_axis(pd.DatetimeIndex(s.index).as_unit("ns")) for s in (ons, usdtry, usdtry_yf)
    )
    o = hizala(ons, takvim, 0)
    # EVDS kuru erişim tarihine taşınır (config ek_gecikme_is_gunu, EVDS için -1)
    usdtry = usdtry.set_axis(
        erisim_tarihi(pd.DatetimeIndex(usdtry.index), kur_gecikme).as_unit("ns")
    )
    usdtry = usdtry[~usdtry.index.duplicated(keep="last")]
    evds = hizala(usdtry, takvim, 0)
    yas = _gozlem_yasi(usdtry, takvim)
    yf = hizala(usdtry_yf, takvim, 0)
    evds_taze = evds.notna() & (yas <= max_yas)
    kur = evds.where(evds_taze, yf)
    kaynak = pd.Series(
        np.where(
            evds_taze,
            f"turetilmis:ONS_USD*USDTRY/{bolen}",
            f"turetilmis:ONS_USD*USDTRY_YF/{bolen}",
        ),
        index=takvim,
    )
    df = pd.DataFrame(
        {"deger": o * kur / bolen, "kaynak": kaynak, "yedek": ~evds_taze},
        index=takvim,
    )
    return df[o.notna() & kur.notna()]


def _oku(conn, kod: str, bas: date, bit: date) -> pd.Series:
    with conn.cursor() as cur:
        cur.execute(
            "SELECT tarih, deger FROM gosterge WHERE kod = %s AND tarih BETWEEN %s AND %s "
            "ORDER BY tarih",
            (kod, bas, bit),
        )
        satirlar = cur.fetchall()
    idx = pd.DatetimeIndex([pd.Timestamp(t) for t, _ in satirlar]).as_unit("ns")
    return pd.Series([float(v) for _, v in satirlar], index=idx, dtype="float64", name=kod)


def cek(conn, baslangic: date, bitis: date, durum: KaynakDurumu) -> int:
    """[baslangic, bitis] için gram fiyatı türetip gunluk_fiyat'a yazar."""
    yazilan = 0
    # Bugünün gram kapanışı henüz kesinleşmedi (ons kapanışı yok) → en geç dün yazılır.
    bitis = min(bitis, bugun_tsi() - timedelta(days=1))
    with durum.kaynak("gram"):
        oku_bas = baslangic - timedelta(days=OKUMA_GERI_GUN)
        ons = _oku(conn, "ONS_USD", oku_bas, bitis)
        if ons.empty:
            raise RuntimeError("ONS_USD verisi yok (önce market çekimi gerekli)")
        # İleri tarihli EVDS kuru (geçerlilik tarihi) zaten açıklanmıştır; erişim kuralını
        # hizalama uygular. Bu yüzden kur, satır aralığının biraz ötesine kadar okunur.
        usdtry = _oku(conn, "USDTRY", oku_bas, bitis + timedelta(days=10))
        usdtry_yf = _oku(conn, "USDTRY_YF", oku_bas, bitis)
        takvim = tr_is_gunleri(oku_bas, bitis)
        bolen = yukle("esikler")["tutarlilik"]["gram_ons_kur_bolen"]
        kur_gecikme = int(gostergeler()["USDTRY"].get("ek_gecikme_is_gunu") or 0)
        df = turet(ons, usdtry, usdtry_yf, takvim, bolen, kur_gecikme=kur_gecikme)
        df = df[(df.index >= pd.Timestamp(baslangic)) & (df.index <= pd.Timestamp(bitis))]
        satirlar = [(t.date(), float(r.deger), r.kaynak) for t, r in df.iterrows()]
        yazilan = fiyat_yaz(conn, URUN, satirlar)
        yedek_n = int(df["yedek"].sum())
        log.info(
            "Gram: %d satır türetildi (%d yedek USDTRY_YF, %d EVDS), %d yazıldı",
            len(df),
            yedek_n,
            len(df) - yedek_n,
            yazilan,
        )
        if yedek_n:
            durum.isaretle("gram", "yedek", f"{yedek_n}/{len(df)} satırda USDTRY_YF yedeği")
    return yazilan


def varsayilan_baslangic(conn) -> date:
    with conn.cursor() as cur:
        cur.execute(
            "SELECT max(f.tarih) FROM gunluk_fiyat f JOIN urun u ON u.id = f.urun_id "
            "WHERE u.kod = %s",
            (URUN,),
        )
        son = cur.fetchone()[0]
    return son - timedelta(days=10) if son else VARSAYILAN_BASLANGIC


def main() -> None:
    gunluk_ayarla()
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--baslangic", type=date.fromisoformat)
    ap.add_argument("--bitis", type=date.fromisoformat)
    a = ap.parse_args()
    durum = KaynakDurumu()
    with baglan() as conn:
        bas = a.baslangic or varsayilan_baslangic(conn)
        bit = a.bitis or date.today()
        n = cek(conn, bas, bit, durum)
        conn.commit()
    print(f"Gram: {n} satır yazıldı")
    print(durum.ozet())
    sys.exit(1 if durum.hepsi_basarisiz else 0)


if __name__ == "__main__":
    main()
