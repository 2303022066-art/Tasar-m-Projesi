"""Saf (naive) modeller — config/model.yaml `saf_modeller`.

Her iki model de yalnızca eğitim penceresinden olasılık kalibrasyonu alır.
"""

from __future__ import annotations

import numpy as np
import pandas as pd


def her_gun_yukselir(y_egitim: pd.Series, n_test: int) -> tuple[np.ndarray, np.ndarray]:
    """Yön her zaman yukarı; olasılık = eğitimdeki yukarı oranı.

    Dönüş: (tahmin_yon[0/1], olasilik_yukari)
    """
    p = float(np.mean(y_egitim)) if len(y_egitim) else 0.5
    return np.ones(n_test, dtype=int), np.full(n_test, p)


def dunku_yon(son_gun_getiri: pd.Series) -> np.ndarray:
    """Son 1 günlük gram getirisinin işareti (0 getiri yukarı sayılır)."""
    return (son_gun_getiri.to_numpy() >= 0).astype(int)


def dunku_yon_surer(
    egitim_son_gun: pd.Series, y_egitim: pd.Series, test_son_gun: pd.Series
) -> tuple[np.ndarray, np.ndarray]:
    """Yön = dünkü yön; olasılık = bu kuralın eğitimdeki isabet oranı a ile
    (tahmin yukarıysa a, aşağıysa 1-a)."""
    tahmin_egitim = dunku_yon(egitim_son_gun)
    a = float(np.mean(tahmin_egitim == y_egitim.to_numpy())) if len(y_egitim) else 0.5
    tahmin = dunku_yon(test_son_gun)
    return tahmin, np.where(tahmin == 1, a, 1 - a)
