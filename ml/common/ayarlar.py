"""Yapılandırma (config/*.yaml) ve ortam değişkenleri.

Kodda sabit eşik bulunmaz; değerler config/ altından okunur.
Gizli bilgiler yalnızca ortam değişkeninden (.env veya GitHub Secrets) gelir.
"""

from __future__ import annotations

import os
from functools import cache
from pathlib import Path
from typing import Any

import yaml

KOK = Path(__file__).resolve().parents[2]
CONFIG = KOK / "config"

try:  # .env yalnızca yerelde vardır; CI'da değişkenler Secrets'tan gelir.
    from dotenv import load_dotenv

    load_dotenv(KOK / ".env", override=False)
except ImportError:  # pragma: no cover
    pass


@cache
def yukle(ad: str) -> dict[str, Any]:
    """config/<ad>.yaml dosyasını sözlük olarak döndürür."""
    with open(CONFIG / f"{ad}.yaml", encoding="utf-8") as f:
        return yaml.safe_load(f)


def ortam(ad: str, zorunlu: bool = True) -> str | None:
    """Ortam değişkeni okur. Değer günlüğe asla yazılmaz."""
    deger = os.environ.get(ad, "").strip()
    if not deger:
        if zorunlu:
            raise RuntimeError(f"Ortam değişkeni eksik: {ad} (.env.example'a bakın)")
        return None
    return deger


def gostergeler() -> dict[str, dict[str, Any]]:
    """config/gostergeler.yaml → {kod: tanım}."""
    return {g["kod"]: g for g in yukle("gostergeler")["gostergeler"]}
