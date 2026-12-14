"""Faz 2 geri test motoru testleri (yapay veri; fixture'lar yalnızca burada)."""

from __future__ import annotations

import copy

import numpy as np
import pandas as pd
import pytest

from ml.common.ayarlar import yukle
from ml.models import train_backtest as tb
from ml.models.baselines import dunku_yon_surer, her_gun_yukselir
from ml.models.intervals import aralik_fit, kapsama


@pytest.fixture(scope="module")
def ayar() -> dict:
    a = copy.deepcopy(yukle("model"))
    a["walk_forward"]["ilk_egitim_is_gunu"] = 200
    a["walk_forward"]["yeniden_egitim_is_gunu"] = 50
    a["modeller"]["xgboost"]["n_estimators"] = 20
    return a


@pytest.fixture(scope="module")
def vs() -> tb.VeriSeti:
    """Hafif sinyal içeren yapay veri: getiri, x1 ile zayıf ilişkili."""
    rng = np.random.default_rng(7)
    n = 500
    idx = pd.bdate_range("2018-01-01", periods=n)
    x1 = rng.normal(size=n)
    gunluk = 0.002 * x1 + rng.normal(0, 0.01, n)
    fiyat = 100 * np.exp(np.cumsum(gunluk))
    g = pd.Series(fiyat, index=idx)
    X = pd.DataFrame(
        {
            "x1": x1,
            "x2": rng.normal(size=n),
            tb.SON_GUN: np.log(g / g.shift(1)).fillna(0.0),
            tb.SIGMA: pd.Series(gunluk, index=idx).rolling(20, min_periods=1).std().bfill(),
        },
        index=idx,
    )
    y = pd.DataFrame({f"getiri_h{h}": np.log(g.shift(-h) / g) for h in (1, 5)}, index=idx)
    return tb.VeriSeti(X, y, pd.Series(np.arange(n), index=idx))


def test_arindirma_egitim_hedefi_testten_once_gerceklesir():
    konum = pd.Series(np.arange(100))
    m = tb.egitim_maskesi(konum, test_baslangic_konum=60, h=5)
    assert konum[m].max() == 55  # 55 + 5 <= 60
    assert konum[m].max() + 5 <= 60


@pytest.mark.parametrize("h", [1, 5])
def test_walk_forward_arindirma_ve_siralama(vs, ayar, h):
    t = tb.walk_forward(vs, h, ayar, modeller=("lojistik",))
    for _, g in t.groupby("katman"):
        ilk_test = vs.konum.loc[g.index.min()]
        egitim_son = vs.konum.loc[g["egitim_son"].iloc[0]]
        assert egitim_son + h <= ilk_test
    assert t.index.is_monotonic_increasing and t.index.is_unique


def test_scaler_yalnizca_egitim_penceresinde_fit_edilir(vs, ayar, monkeypatch):
    kayit = []
    orijinal = tb.model_kur

    def kaydeden(ad, a):
        m = orijinal(ad, a)
        kayit.append(m)
        return m

    monkeypatch.setattr(tb, "model_kur", kaydeden)
    h = 5
    t = tb.walk_forward(vs, h, ayar, modeller=("lojistik",))
    r = vs.getiri[f"getiri_h{h}"]
    X = vs.X[r.notna()]
    konum = vs.konum[r.notna()]
    for (_, g), model in zip(t.groupby("katman"), kayit, strict=True):
        maske = tb.egitim_maskesi(konum, int(vs.konum.loc[g.index.min()]), h)
        beklenen = X[maske].mean().to_numpy()
        np.testing.assert_allclose(model.named_steps["olcek"].mean_, beklenen, rtol=1e-12)
        # Test satırları ortalamaya karışsaydı fark olurdu:
        karisik = X[maske | X.index.isin(g.index)].mean().to_numpy()
        assert not np.allclose(model.named_steps["olcek"].mean_, karisik)


def test_tekrar_uretilebilirlik_sabit_tohum(vs, ayar):
    a = tb.walk_forward(vs, 1, ayar)
    b = tb.walk_forward(vs, 1, ayar)
    pd.testing.assert_frame_equal(a, b)


def test_aralik_kapsama_bilinen_dagilimda_yaklasik_yuzde_80():
    rng = np.random.default_rng(3)
    sigma = pd.Series(rng.uniform(0.005, 0.03, 6000))
    r = pd.Series(rng.normal(0, 1, 6000)) * sigma  # z ~ N(0,1)
    am = aralik_fit(r[:3000], sigma[:3000], h=1)
    q = am.tahmin(sigma[3000:], h=1)
    k = kapsama(r[3000:].to_numpy(), q[:, 0], q[:, 2])
    assert 0.77 <= k <= 0.83, k
    assert q[:, 0].mean() < q[:, 1].mean() < q[:, 2].mean()


def test_kapsama_hesabi():
    assert kapsama(np.array([0.0, 1.0, 2.0, 3.0]), np.zeros(4), np.full(4, 2.0)) == 0.75


def test_saf_modeller():
    yon, p = her_gun_yukselir(pd.Series([1, 1, 0, 1]), 3)
    assert yon.tolist() == [1, 1, 1] and p.tolist() == [0.75] * 3
    yon, p = dunku_yon_surer(
        pd.Series([0.01, -0.02, 0.03, 0.01]), pd.Series([1, 0, 1, 0]), pd.Series([-0.5, 0.2])
    )
    assert yon.tolist() == [0, 1]
    assert p.tolist() == pytest.approx([0.25, 0.75])  # eğitim isabeti 3/4


def test_mcnemar_tek_yonlu():
    dm = np.array([True] * 30 + [False] * 10 + [True] * 50)
    ds = np.array([False] * 30 + [True] * 10 + [True] * 50)
    s = tb.mcnemar_tek_yonlu(dm, ds)
    assert s["b_model_dogru_saf_yanlis"] == 30 and s["c_model_yanlis_saf_dogru"] == 10
    assert s["p"] < 0.01
    assert tb.mcnemar_tek_yonlu(ds, dm)["p"] > 0.99


def test_ozet_alanlari(vs, ayar):
    t = tb.walk_forward(vs, 5, ayar)
    o = tb.ozetle(t, 5, ayar)
    assert set(o["metrikler"]) == {"lojistik", "xgboost", "her_gun_yukselir", "dunku_yon_surer"}
    assert len(o["anlamlilik"]["lojistik"]["alt_ornekler"]) == 5
    assert o["canli_model"] in tb.MODELLER
    assert 0 <= o["aralik_kapsama"] <= 1
