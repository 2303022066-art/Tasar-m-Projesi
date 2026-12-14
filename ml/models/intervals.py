"""Aralık tahmini: oynaklık ölçekli ampirik kantiller (config/model.yaml `aralik`).

z = r_h / (sigma20 * sqrt(h)) eğitim penceresinde hesaplanır; Q10/Q50/Q90(z) alınır.
Test satırı için aralık = sigma20_t * sqrt(h) * Q(z). sigma20_t, t'ye kadarki 20 günlük
günlük log getiri std'sidir (geçmişe bakar). TL krizlerinde aralık kendiliğinden genişler.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd


@dataclass(frozen=True)
class AralikModeli:
    kantiller: tuple[float, ...]
    z_kantilleri: tuple[float, ...]

    def tahmin(self, sigma: pd.Series | np.ndarray, h: int) -> np.ndarray:
        """Satır başına kantil getirileri (n × len(kantiller))."""
        s = np.asarray(sigma, dtype=float)[:, None] * np.sqrt(h)
        return s * np.asarray(self.z_kantilleri)[None, :]


def aralik_fit(
    getiri_h: pd.Series, sigma: pd.Series, h: int, kantiller=(0.10, 0.50, 0.90)
) -> AralikModeli:
    olcek = sigma * np.sqrt(h)
    z = (getiri_h / olcek).replace([np.inf, -np.inf], np.nan).dropna()
    if z.empty:
        raise ValueError("Aralık modeli için eğitim verisi yok")
    return AralikModeli(tuple(kantiller), tuple(float(np.quantile(z, q)) for q in kantiller))


def kapsama(gercek: np.ndarray, alt: np.ndarray, ust: np.ndarray) -> float:
    g = np.asarray(gercek, dtype=float)
    return float(np.mean((g >= alt) & (g <= ust)))
