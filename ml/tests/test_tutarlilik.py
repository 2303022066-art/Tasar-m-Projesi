"""Tutarlılık testleri: gram ≈ (ons × kur) / 31,1035.

* Saf test: formül.
* Veri tabanı testleri (DATABASE_URL yoksa ya da ilgili seri henüz yoksa atlanır):
  1. Türetilmiş günlük gram (gunluk_fiyat) ile bağımsız EVDS aylık külçe altın (TL/gr,
     prim dahil) aylık ortalamaları makul bantta (esikler.yaml tutarlilik).
  2. EVDS USD/TRY ile Yahoo USDTRY=X aynı günlerde makul bantta.
  3. gunluk_fiyat ile ons × kur yeniden hesabı birebir uyumlu.
"""

from __future__ import annotations

import os

import numpy as np
import pandas as pd
import pytest

from ml.common.ayarlar import yukle
from ml.features.build_features import gram_turet

ESIK = yukle("esikler")["tutarlilik"]
BANT = ESIK["max_mutlak_sapma_orani"]
DB = pytest.mark.skipif(not os.environ.get("DATABASE_URL"), reason="DATABASE_URL yok")


def test_gram_formulu():
    panel = pd.DataFrame({"ONS_USD": [2000.0, 3110.35], "USDTRY": [31.1035, 10.0]})
    g = gram_turet(panel)
    assert g.tolist() == pytest.approx([2000.0, 1000.0])


def _seri(conn, kod: str) -> pd.Series:
    df = pd.read_sql(
        "SELECT tarih, deger FROM gosterge WHERE kod = %(k)s ORDER BY tarih",
        conn,
        params={"k": kod},
        parse_dates=["tarih"],
    )
    return df.set_index("tarih")["deger"]


def _gram(conn) -> pd.DataFrame:
    return pd.read_sql(
        "SELECT gf.tarih, gf.kapanis, gf.kaynak FROM gunluk_fiyat gf "
        "JOIN urun u ON u.id = gf.urun_id WHERE u.kod = 'XAUTRY' ORDER BY gf.tarih",
        conn,
        parse_dates=["tarih"],
    ).set_index("tarih")


@pytest.fixture(scope="module")
def conn():
    if not os.environ.get("DATABASE_URL"):
        pytest.skip("DATABASE_URL yok")
    from ml.common.db import baglan

    c = baglan()
    yield c
    c.close()


@DB
def test_turetilmis_gram_aylik_kulce_ile_uyumlu(conn):
    gram = _gram(conn)
    kulce = _seri(conn, "KULCE_ALTIN_AYLIK")
    if gram.empty or kulce.empty:
        pytest.skip("gram veya aylık külçe serisi henüz yok")
    aylik = gram["kapanis"].resample("MS").mean()
    ortak = pd.concat([aylik.rename("turetilmis"), kulce.rename("kulce")], axis=1).dropna()
    assert len(ortak) >= 12
    sapma = (ortak["turetilmis"] / ortak["kulce"] - 1).abs()
    # Külçe fiyatı yurt içi prim içerir (sapma sistematik, bkz. esikler.yaml ve FAZ_1 raporu).
    assert sapma.median() <= ESIK["aylik_kulce_medyan_sapma"], sapma.describe().to_string()
    assert sapma.max() <= ESIK["aylik_kulce_max_sapma"], sapma.sort_values().tail(5).to_string()


@DB
def test_evds_ve_yahoo_kur_uyumlu(conn):
    evds, yf = _seri(conn, "USDTRY"), _seri(conn, "USDTRY_YF")
    if evds.empty or yf.empty:
        pytest.skip("EVDS veya Yahoo kuru henüz yok")
    ortak = pd.concat([evds.rename("evds"), yf.rename("yf")], axis=1).dropna()
    sapma = (ortak["yf"] / ortak["evds"] - 1).abs()
    assert (sapma <= BANT).mean() >= 0.99, sapma.sort_values().tail(10).to_string()


@DB
def test_gunluk_fiyat_formulle_yeniden_uretilir(conn):
    gram = _gram(conn)
    if gram.empty:
        pytest.skip("gunluk_fiyat boş")
    from ml.features.build_features import gecikmeler
    from ml.features.calendar_align import hizala

    gec = gecikmeler()
    takvim = pd.DatetimeIndex(gram.index).as_unit("ns")
    ons = hizala(_seri(conn, "ONS_USD"), takvim, 0)
    kur_kodu = {k: hizala(_seri(conn, k), takvim, gec[k]) for k in ("USDTRY", "USDTRY_YF")}
    kontrol = 0
    for t in takvim[-250:]:
        kod = "USDTRY_YF" if "USDTRY_YF" in gram.at[t, "kaynak"] else "USDTRY"
        beklenen = ons[t] * kur_kodu[kod][t] / ESIK["gram_ons_kur_bolen"]
        assert np.isclose(gram.at[t, "kapanis"], beklenen, rtol=1e-9), t
        kontrol += 1
    assert kontrol > 100
