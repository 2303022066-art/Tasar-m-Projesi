"""Canlı tahmin çekirdeği ve günlük hat testleri (yapay veri; fixture'lar yalnızca burada)."""

from __future__ import annotations

import copy
import math
import os
from datetime import date

import numpy as np
import pandas as pd
import pytest

from ml.common.ayarlar import yukle
from ml.features.calendar_align import tr_is_gunleri
from ml.models import predict as pr
from ml.models import train_backtest as tb


@pytest.fixture(scope="module")
def ayar() -> dict:
    a = copy.deepcopy(yukle("model"))
    a["modeller"]["xgboost"]["n_estimators"] = 20
    return a


@pytest.fixture(scope="module")
def ozet() -> dict:
    uf = {"canli_model": "xgboost", "canli_model_saf_modeli_gecti": False}
    return {"ufuklar": {"1": dict(uf), "5": dict(uf)}}


@pytest.fixture(scope="module")
def veri() -> tuple[tb.VeriSeti, pd.DataFrame]:
    rng = np.random.default_rng(11)
    idx = tr_is_gunleri("2018-01-01", "2020-03-20")
    n = len(idx)
    ons = pd.Series(1300 * np.exp(np.cumsum(rng.normal(0, 0.008, n))), index=idx)
    kur = pd.Series(5 * np.exp(np.cumsum(rng.normal(0.0005, 0.005, n))), index=idx)
    g = ons * kur / 31.1035
    gunluk = np.log(g / g.shift(1))
    X = pd.DataFrame(
        {
            "x1": rng.normal(size=n),
            "x2": rng.normal(size=n),
            tb.SON_GUN: gunluk.fillna(0.0),
            tb.SIGMA: gunluk.rolling(20, min_periods=1).std().bfill(),
        },
        index=idx,
    )
    y = pd.DataFrame({f"getiri_h{h}": np.log(g.shift(-h) / g) for h in (1, 5)}, index=idx)
    vs = tb.VeriSeti(X, y, pd.Series(np.arange(n), index=idx))
    return vs, pd.DataFrame({"ONS_USD": ons, "USDTRY": kur, "XAUTRY": g})


def test_iki_ufuk_ve_degerler(veri, ayar, ozet):
    vs, panel = veri
    out = pr.canli_tahminler(vs, panel, ayar, ozet)
    assert [s["ufuk_gun"] for s in out] == [1, 5]
    for s in out:
        assert s["alt_sinir"] <= s["tipik_getiri"] <= s["ust_sinir"]
        assert 0 <= s["yon_olasiligi"] <= 1
        assert s["tarih"] == vs.X.index[-1].date()
        assert s["model_surumu"] == f"{ayar['surum']}-xgboost-volq"
        assert s["saf_modeli_gecti"] is False
        assert s["ornek_sayisi"] is None and s["benzer_olaylar_json"] is None
        k = s["kanal_aciklama"]
        assert k["pencere_gun"] == s["ufuk_gun"]
        assert math.isclose(k["toplam"], k["ons_katkisi"] + k["kur_katkisi"], abs_tol=1e-12)
        assert k["baskin_kanal"] in ("ons", "kur", "karma")


def test_hedef_tarih_h_is_gunu_sonra(veri, ayar, ozet):
    vs, panel = veri
    t = vs.X.index[-1]
    for s in pr.canli_tahminler(vs, panel, ayar, ozet):
        hedef = pd.Timestamp(s["hedef_tarih"])
        arada = tr_is_gunleri(t + pd.Timedelta(days=1), hedef)
        assert hedef > t and hedef in arada
        assert len(arada) == s["ufuk_gun"]


def test_arindirma_egitim_hedefi_t_ye_kadar_gerceklesir(veri, ayar, ozet, monkeypatch):
    vs, panel = veri
    kayit: dict[int, list] = {}
    gercek = tb.model_kur

    def sahte(ad, a):
        m = gercek(ad, a)
        orijinal = m.fit

        def fit(X, y):
            kayit.setdefault(len(kayit) + 1, []).append(X.index)
            return orijinal(X, y)

        m.fit = fit
        return m

    monkeypatch.setattr(pr, "model_kur", sahte)
    pr.canli_tahminler(vs, panel, ayar, ozet)
    konum_t = int(vs.konum.iloc[-1])
    for h, idx_listesi in zip((1, 5), kayit.values(), strict=True):
        egit = idx_listesi[0]
        assert int(vs.konum.loc[egit].max()) + h <= konum_t
        assert vs.getiri.loc[egit, f"getiri_h{h}"].notna().all()


def test_baskin_kanal():
    assert pr.baskin_kanal(0.03, 0.01) == "ons"
    assert pr.baskin_kanal(-0.03, 0.01) == "ons"
    assert pr.baskin_kanal(0.005, -0.02) == "kur"
    assert pr.baskin_kanal(0.01, 0.015) == "karma"
    assert pr.baskin_kanal(0.02, 0.01) == "karma"  # tam 2 kat: karma


# --------------------------------------------------------------------------- veri tabanı

db = pytest.mark.skipif(not os.environ.get("DATABASE_URL"), reason="DATABASE_URL yok")


def _sahte_satir(h: int, hedef: date) -> dict:
    return {
        "tarih": date(2000, 1, 3),
        "ufuk_gun": h,
        "hedef_tarih": hedef,
        "yon_olasiligi": 0.5,
        "alt_sinir": -0.01,
        "tipik_getiri": 0.0,
        "ust_sinir": 0.01,
        "ornek_sayisi": None,
        "yukari_orani": None,
        "benzer_olaylar_json": None,
        "kanal_aciklama": {"pencere_gun": h, "ons_katkisi": 0.0, "kur_katkisi": 0.0, "toplam": 0.0},
        "model_surumu": "test",
        "saf_modeli_gecti": None,
    }


@db
def test_upsert_iki_kez_iki_satir():
    from ml.common.db import baglan
    from ml.pipeline.daily_run import tahmin_yaz

    satirlar = [_sahte_satir(1, date(2000, 1, 4)), _sahte_satir(5, date(2000, 1, 10))]
    with baglan() as c:
        try:
            tahmin_yaz(c, satirlar, {"market": "ok"})
            tahmin_yaz(c, satirlar, {"market": "ok", "guncellik": "ok"})
            with c.cursor() as cur:
                cur.execute("SELECT count(*) FROM tahmin WHERE tarih = %s", (date(2000, 1, 3),))
                assert cur.fetchone()[0] == 2
        finally:
            c.rollback()


@db
def test_gerceklesen_guncelle_dogru_deger():
    from ml.common.db import baglan
    from ml.pipeline.daily_run import gerceklesen_guncelle, tahmin_yaz

    with baglan() as c:
        try:
            with c.cursor() as cur:
                for tarih, kapanis in ((date(2000, 1, 3), 100.0), (date(2000, 1, 4), 110.0)):
                    cur.execute(
                        "INSERT INTO gunluk_fiyat (urun_id, tarih, kapanis, kaynak) "
                        "VALUES ((SELECT id FROM urun WHERE kod = 'XAUTRY'), %s, %s, 'test')",
                        (tarih, kapanis),
                    )
            tahmin_yaz(c, [_sahte_satir(1, date(2000, 1, 4))], {})
            tahmin_yaz(c, [_sahte_satir(5, date(2000, 1, 10))], {})  # hedef kapanışı yok
            assert gerceklesen_guncelle(c) >= 1
            with c.cursor() as cur:
                cur.execute(
                    "SELECT ufuk_gun, gerceklesen_getiri FROM tahmin WHERE tarih = %s "
                    "ORDER BY ufuk_gun",
                    (date(2000, 1, 3),),
                )
                (h1, r1), (h5, r5) = cur.fetchall()
            assert math.isclose(r1, math.log(1.1), rel_tol=1e-12)
            assert r5 is None
            # yeniden upsert gerçekleşen değeri silmez
            tahmin_yaz(c, [_sahte_satir(1, date(2000, 1, 4))], {})
            with c.cursor() as cur:
                cur.execute(
                    "SELECT gerceklesen_getiri FROM tahmin WHERE tarih = %s AND ufuk_gun = 1",
                    (date(2000, 1, 3),),
                )
                assert cur.fetchone()[0] is not None
        finally:
            c.rollback()
