"""TR iş günü takvimi ve hizalama testleri."""

from __future__ import annotations

import pandas as pd
import pytest

from ml.features.calendar_align import hizala, tr_is_gunleri


@pytest.fixture(scope="module")
def takvim() -> pd.DatetimeIndex:
    return tr_is_gunleri("2015-01-01", "2026-12-31")


@pytest.mark.parametrize(
    "tatil",
    [
        "2015-01-01",  # Yılbaşı
        "2019-07-15",  # Demokrasi ve Millî Birlik Günü (2017'den itibaren tatil)
        "2019-04-23",  # Ulusal Egemenlik ve Çocuk Bayramı
        "2023-05-01",  # Emek ve Dayanışma Günü
        "2024-04-10",  # Ramazan Bayramı 1. gün
        "2024-06-17",  # Kurban Bayramı 2. gün
        "2024-10-29",  # Cumhuriyet Bayramı
        "2025-03-31",  # Ramazan Bayramı 2. gün
    ],
)
def test_resmi_tatiller_takvimde_yok(takvim, tatil):
    assert pd.Timestamp(tatil) not in takvim


@pytest.mark.parametrize("arife", ["2024-04-09", "2024-06-15"])
def test_arife_ve_normal_gunler(takvim, arife):
    t = pd.Timestamp(arife)
    if t.day_of_week < 5:  # 2024-04-09 Salı (arife yarım gün → iş günü)
        assert t in takvim
    else:  # 2024-06-15 Cumartesi
        assert t not in takvim


def test_hafta_sonu_yok_ve_sirali(takvim):
    assert (takvim.day_of_week < 5).all()
    assert takvim.is_monotonic_increasing and takvim.is_unique


def test_yaklasik_3000_islem_gunu():
    n = len(tr_is_gunleri("2015-01-01", "2026-12-11"))
    assert 2850 <= n <= 3050, n


def test_tatil_gunu_gecmis_degerle_dolar():
    takvim = tr_is_gunleri("2024-10-25", "2024-11-01")  # 29 Ekim tatil
    abd = pd.Series(
        {
            pd.Timestamp("2024-10-28"): 1.0,
            pd.Timestamp("2024-10-29"): 2.0,
            pd.Timestamp("2024-10-30"): 3.0,
        }
    )
    h = hizala(abd, takvim)
    assert pd.Timestamp("2024-10-29") not in h.index
    assert h[pd.Timestamp("2024-10-28")] == 1.0
    assert h[pd.Timestamp("2024-10-30")] == 3.0  # 29 Ekim gözlemi 30 Ekim'de gözlemle ezilir
    assert pd.isna(h[pd.Timestamp("2024-10-25")])  # ilk gözlemden önce: geriye doldurma yok
