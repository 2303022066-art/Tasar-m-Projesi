"""Finansal haber duygu skoru: ProsusAI/finbert (CPU, transformers pipeline).

skor = P(positive) - P(negative)  ∈ [-1, 1];  etiket = argmax → pozitif | negatif | notr.
Model önbelleği HF_HOME (varsayılan: <repo>/.cache/hf, git'te yok sayılır). Model tembel
yüklenir (tek örnek); import anında ağır bir şey yapılmaz.

    python -m ml.events.duygu --test
"""

from __future__ import annotations

import argparse
import os
import time
from collections.abc import Sequence
from threading import Lock

from ml.common.ayarlar import KOK

MODEL = "ProsusAI/finbert"
_ETIKET = {"positive": "pozitif", "negative": "negatif", "neutral": "notr"}

_boru = None
_kilit = Lock()


def _boru_al():
    global _boru
    with _kilit:
        if _boru is None:
            os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
            os.environ.setdefault("HF_HOME", str(KOK / ".cache" / "hf"))
            from transformers import pipeline  # ağır import: tembel

            _boru = pipeline(
                "text-classification",
                model=MODEL,
                top_k=None,
                device=-1,
                truncation=True,
                max_length=512,
            )
    return _boru


def metin_hazirla(baslik: str, ozet: str | None) -> str:
    return f"{baslik.strip()}. {ozet.strip()}" if ozet and ozet.strip() else baslik.strip()


def skorla(metinler: Sequence[str], batch: int = 16) -> list[tuple[float, str]]:
    """Her metin için (skor, etiket)."""
    if not metinler:
        return []
    cikti = _boru_al()(list(metinler), batch_size=batch)
    sonuc = []
    for olasiliklar in cikti:
        p = {d["label"].lower(): float(d["score"]) for d in olasiliklar}
        skor = p.get("positive", 0.0) - p.get("negative", 0.0)
        etiket = _ETIKET[max(p, key=p.get)]
        sonuc.append((max(-1.0, min(1.0, skor)), etiket))
    return sonuc


ORNEKLER = [
    "Fed cuts rates by 25 basis points as inflation cools.",
    "Gold slumps as central bank signals more rate hikes ahead.",
    "The committee will meet on Wednesday to discuss the agenda.",
]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--test", action="store_true", help="3 örnek başlığı skorla")
    ap.parse_args()
    t0 = time.perf_counter()
    for metin, (skor, etiket) in zip(ORNEKLER, skorla(ORNEKLER), strict=True):
        print(f"{skor:+.3f}  {etiket:8s} {metin}")
    print(f"Süre (yükleme dahil): {time.perf_counter() - t0:.1f} sn")


if __name__ == "__main__":
    main()
