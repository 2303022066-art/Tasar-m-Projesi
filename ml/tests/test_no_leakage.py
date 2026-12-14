"""Veri sızıntısı testleri (H1).

Ana özellik testi: Satır t'nin özellikleri, YALNIZCA t'de erişilebilir gözlemlerle
(erisim(s) <= t) yeniden hesaplandığında tam veriyle hesaplanan değerle birebir aynı olmalı.
Aynı değilse bir özellik, t'de henüz bilinmeyen bir bilgiyi kullanıyor demektir.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from ml.features.build_features import GRAM, hedefler, ozellikler
from ml.features.calendar_align import erisim_tarihi, hizala, hizali_panel, tr_is_gunleri

BAS, BIT = "2019-01-01", "2020-12-31"
GECIKME = {"DGS10": 1, "DGS2": 1, "DFF": 1, "T10YIE": 1, "GPRD": 1, "GPRD_THREAT": 1}


def _rastgele_yuruyus(idx: pd.DatetimeIndex, seed: int, baslangic: float = 100.0) -> pd.Series:
    rng = np.random.default_rng(seed)
    return pd.Series(baslangic * np.exp(np.cumsum(rng.normal(0, 0.01, len(idx)))), index=idx)


@pytest.fixture(scope="module")
def ham() -> dict[str, pd.Series]:
    """Farklı takvimlerle sentetik ham seriler (yalnızca testte kullanılır)."""
    abd = pd.bdate_range(BAS, BIT)  # ABD işlem günleri yaklaşığı
    abd = abd[~abd.isin(pd.to_datetime(["2019-07-04", "2019-12-25", "2020-11-26"]))]
    takvim_gunleri = pd.date_range(BAS, BIT, freq="D")  # GPR hafta sonu da yayımlar
    s = {
        "ONS_USD": _rastgele_yuruyus(abd, 1, 1300),
        "USDTRY": _rastgele_yuruyus(pd.bdate_range(BAS, BIT), 2, 5.5),
        "DXY": _rastgele_yuruyus(abd, 3, 95),
        "VIX": _rastgele_yuruyus(abd, 4, 15),
        "SP500": _rastgele_yuruyus(abd, 5, 2800),
        "PETROL_WTI": _rastgele_yuruyus(abd, 6, 60),
        "XLF": _rastgele_yuruyus(abd, 7, 28),
        "DGS10": _rastgele_yuruyus(abd, 8, 2.0),
        "DGS2": _rastgele_yuruyus(abd, 9, 1.8),
        "GPRD": _rastgele_yuruyus(takvim_gunleri, 10, 100),
        "GPRD_THREAT": _rastgele_yuruyus(takvim_gunleri, 11, 100),
    }
    # Serilerden biri geç başlar: geriye doldurma yasağı burada sınanır.
    s["DFF"] = _rastgele_yuruyus(abd[abd >= "2019-06-03"], 12, 2.4)
    s[GRAM] = (s["ONS_USD"] * s["USDTRY"].reindex(abd).ffill() / 31.1035).dropna()
    return s


def _ozellik_uret(ham: dict[str, pd.Series], takvim: pd.DatetimeIndex) -> pd.DataFrame:
    return ozellikler(hizali_panel(ham, GECIKME, takvim))


def _t_aninda_bilinen(ham: dict[str, pd.Series], t: pd.Timestamp) -> dict[str, pd.Series]:
    """Yalnızca satır t'de erişilebilir gözlemler: erisim(s) <= t."""
    kesik = {}
    for kod, s in ham.items():
        erisim = erisim_tarihi(pd.DatetimeIndex(s.index), GECIKME.get(kod, 0))
        kesik[kod] = s[np.asarray(erisim <= t)]
    return kesik


def test_ozellikler_gelecek_bilgisi_icermez(ham):
    takvim = tr_is_gunleri(BAS, BIT)
    tam = _ozellik_uret(ham, takvim)
    rng = np.random.default_rng(0)
    secilen = sorted(rng.choice(np.arange(30, len(takvim) - 10), size=25, replace=False))
    for i in secilen:
        t = takvim[i]
        kesik = _ozellik_uret(_t_aninda_bilinen(ham, t), takvim[: i + 1])
        pd.testing.assert_series_equal(
            tam.loc[t], kesik.loc[t], check_names=False, obj=f"özellik satırı {t.date()}"
        )


def test_gelecekteki_degisiklik_gecmis_ozellikleri_etkilemez(ham):
    """t sonrasındaki tüm ham değerler bozulursa t ve öncesi özellikler değişmemeli."""
    takvim = tr_is_gunleri(BAS, BIT)
    t = takvim[300]
    # Yalnızca t'den SONRA erişilebilir olan gözlemler bozulur
    bozuk = {
        k: s.where(
            np.asarray(erisim_tarihi(pd.DatetimeIndex(s.index), GECIKME.get(k, 0)) <= t),
            s * 3.0,
        )
        for k, s in ham.items()
    }
    a = _ozellik_uret(ham, takvim).loc[:t]
    b = _ozellik_uret(bozuk, takvim).loc[:t]
    pd.testing.assert_frame_equal(a, b)


def test_fred_ek_gecikme_uygulanir():
    takvim = tr_is_gunleri("2020-03-02", "2020-03-31")
    gozlem = pd.Series(
        np.arange(len(pd.bdate_range("2020-03-02", "2020-03-31")), dtype=float),
        index=pd.bdate_range("2020-03-02", "2020-03-31"),
    )
    h0 = hizala(gozlem, takvim, 0)
    h1 = hizala(gozlem, takvim, 1)
    # Gecikme 1: satır t, en geç t'den bir önceki iş gününün değerini görür.
    for t in takvim[1:]:
        assert h1[t] == gozlem[gozlem.index <= t - pd.offsets.BDay(1)].iloc[-1]
        assert h0[t] == gozlem[gozlem.index <= t].iloc[-1]
    # İlk satırda gecikmeli seri henüz erişilebilir değil → NaN (geriye doldurma yok)
    assert np.isnan(h1.iloc[0])


def test_geriye_doldurma_yok(ham):
    takvim = tr_is_gunleri(BAS, BIT)
    panel = hizali_panel(ham, GECIKME, takvim)
    ilk_erisim = erisim_tarihi(pd.DatetimeIndex([ham["DFF"].index.min()]), 1)[0]
    assert panel.loc[panel.index < ilk_erisim, "DFF"].isna().all()
    assert panel.loc[ilk_erisim:, "DFF"].notna().all()


def test_hafta_sonu_gozlemi_pazartesiye_aktarilir():
    cumartesi = pd.Timestamp("2020-03-07")
    assert erisim_tarihi(pd.DatetimeIndex([cumartesi]), 0)[0] == pd.Timestamp("2020-03-09")
    assert erisim_tarihi(pd.DatetimeIndex([cumartesi]), 1)[0] == pd.Timestamp("2020-03-10")


def test_hedefler_yalnizca_gelecege_bakar_ve_ozelliklerde_yok(ham):
    takvim = tr_is_gunleri(BAS, BIT)
    panel = hizali_panel(ham, GECIKME, takvim)
    y = hedefler(panel[GRAM])
    g = panel[GRAM]
    t = takvim[100]
    assert y.loc[t, "getiri_h1"] == pytest.approx(np.log(g.iloc[101] / g.iloc[100]))
    assert y.loc[t, "getiri_h5"] == pytest.approx(np.log(g.iloc[105] / g.iloc[100]))
    assert y["getiri_h5"].iloc[-5:].isna().all()
    X = ozellikler(panel)
    assert not any(c.startswith(("getiri_", "yon_")) for c in X.columns)


@pytest.mark.skipif(not __import__("os").environ.get("DATABASE_URL"), reason="DATABASE_URL yok")
def test_gercek_veride_ozellikler_gelecek_bilgisi_icermez():
    """Aynı özellik testi, veri tabanındaki gerçek serilerle (2015 → bugün)."""
    from ml.features.build_features import db_gozlemleri, gecikmeler, panel_kur
    from ml.features.calendar_align import erisim_tarihi as erisim

    gozlemler, gram = db_gozlemleri("2015-01-01")
    if gram is None or "ONS_USD" not in gozlemler:
        pytest.skip("veri tabanında veri yok")
    gozlemler[GRAM] = gram
    gec = gecikmeler()
    takvim = tr_is_gunleri("2015-01-01", gram.index.max())
    tam = ozellikler(panel_kur(gozlemler, takvim))
    rng = np.random.default_rng(1)
    for i in sorted(rng.choice(np.arange(60, len(takvim)), size=15, replace=False)):
        t = takvim[i]
        kesik = {
            k: s[np.asarray(erisim(pd.DatetimeIndex(s.index), gec.get(k, 0)) <= t)]
            for k, s in gozlemler.items()
        }
        satir = ozellikler(panel_kur(kesik, takvim[: i + 1])).loc[t]
        pd.testing.assert_series_equal(tam.loc[t], satir, check_names=False, obj=str(t.date()))
