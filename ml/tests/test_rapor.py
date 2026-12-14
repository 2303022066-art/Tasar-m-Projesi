# ruff: noqa: E501
"""Geri test raporu üreticisi testleri (sentetik girdi)."""

import re
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from ml.models.rapor import MODELLER, rapor_uret

KOK = Path(__file__).resolve().parents[2]


def tr_kucuk(metin):
    return metin.replace("İ", "i").replace("I", "ı").lower()


def _ozet():
    metr = {
        m: {
            "isabet": 0.5 + i / 100 + 0.00004,
            "mcc": 0.01 * i + 0.00006,
            "brier": 0.25 - i / 1000 + 0.00007,
            "n": 300 + i,
        }
        for i, m in enumerate(MODELLER)
    }
    yil = {"2020": {m: 0.5123 + i / 100 for i, m in enumerate(MODELLER)}}

    def u(h):
        an = {
            "karar_p": 0.7312,
            "b_model_dogru_saf_yanlis": 41,
            "c_model_yanlis_saf_dogru": 47,
            "p": 0.7312,
        }
        if h == 5:
            an = {
                "karar_p": 0.9123,
                "alt_ornekler": {
                    f"kaydirma_{k}": {
                        "b_model_dogru_saf_yanlis": 10 + k,
                        "c_model_yanlis_saf_dogru": 12 + k,
                        "p": 0.5 + k / 20 + 0.0001,
                    }
                    for k in range(5)
                },
            }
        return {
            "h": h,
            "test_baslangic": "2020-01-01",
            "test_bitis": "2020-12-31",
            "katman_sayisi": 3,
            "test_yukari_orani": 0.5678,
            "metrikler": metr,
            "en_iyi_saf_model": "her_gun_yukselir",
            "anlamlilik": {"lojistik": an, "xgboost": an},
            "saf_modeli_gecti": {"lojistik": False, "xgboost": False},
            "canli_model": "xgboost",
            "canli_model_saf_modeli_gecti": False,
            "aralik_kapsama": 0.7654,
            "aralik_kapsama_hedefi": [0.7, 0.9],
            "yillik_isabet": yil,
        }

    return {
        "surum": "v1",
        "tohum": 42,
        "ufuklar": {"1": u(1), "5": u(5)},
        "veri": {
            "satir": 999,
            "ozellik_sayisi": 12,
            "ilk_tarih": "2015-01-30",
            "son_tarih": "2020-12-31",
        },
    }


def _df():
    rng = np.random.default_rng(0)
    parcalar = []
    for h in (1, 5):
        n = 320
        idx = pd.bdate_range("2020-01-01", periods=n, name="tarih")
        d = pd.DataFrame(index=idx)
        d["h"] = h
        d["y"] = rng.integers(0, 2, n)
        d["getiri"] = rng.normal(0, 0.01, n)
        d["q10"], d["q50"], d["q90"] = -0.012, 0.0, 0.012
        for m in ("lojistik", "xgboost"):
            d[f"p_{m}"] = rng.uniform(0.05, 0.95, n)
            d[f"yon_{m}"] = (d[f"p_{m}"] > 0.5).astype(int)
        d["p_her_gun_yukselir"], d["yon_her_gun_yukselir"] = 0.55, 1
        d["p_dunku_yon_surer"], d["yon_dunku_yon_surer"] = 0.5, rng.integers(0, 2, n)
        parcalar.append(d)
    return pd.concat(parcalar)


def test_rapor_uretir(tmp_path):
    ayar = yaml.safe_load((KOK / "config" / "model.yaml").read_text(encoding="utf-8"))
    ozet = _ozet()
    md = rapor_uret(ozet, _df(), ayar, tmp_path)
    assert (tmp_path / "geri_test_raporu.md").read_text(encoding="utf-8") == md
    for u in ozet["ufuklar"].values():
        for m in MODELLER:
            for k in ("isabet", "mcc", "brier"):
                assert f"{u['metrikler'][m][k]:.4f}" in md
        for v in u["yillik_isabet"]["2020"].values():
            assert f"{v:.4f}" in md
    for k in range(5):
        assert f"{0.5 + k / 20 + 0.0001:.4f}" in md
    assert "0.9123" in md and "0.7312" in md
    assert "B planı: olay motoru ve aralık tahmini öne çıkar" in md
    assert md.rstrip().endswith("Bu içerik yatırım tavsiyesi değildir.")
    for ad in (
        "kayan_isabet_h1",
        "kayan_isabet_h5",
        "kalibrasyon_h1",
        "kalibrasyon_h5",
        "kapsama_h1",
        "kapsama_h5",
        "aralik_h1",
    ):
        assert (tmp_path / "img" / f"geri_test_{ad}.png").stat().st_size > 1000
        assert f"img/geri_test_{ad}.png" in md


def test_rapor_yasakli_ifade_yok(tmp_path):
    ayar = yaml.safe_load((KOK / "config" / "model.yaml").read_text(encoding="utf-8"))
    s = yaml.safe_load((KOK / "config" / "yorum_sablonlari.yaml").read_text(encoding="utf-8"))
    md = tr_kucuk(rapor_uret(_ozet(), _df(), ayar, tmp_path))
    kelime = [
        re.compile(r"(?<!\w)" + re.escape(tr_kucuk(k)) + r"(?!\w)") for k in s["yasak_kelimeler"]
    ]
    regex = [re.compile(r, re.IGNORECASE) for r in s["yasak_kalip_regex"]]
    for r in kelime + regex:
        assert not r.search(md), r.pattern
