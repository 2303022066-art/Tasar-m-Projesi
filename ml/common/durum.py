"""Kaynak durumu toplayıcı.

Bir veri kaynağı hata verirse hat düşmez: kaynak atlanır, durumu işaretlenir.
Sonuç `tahmin.veri_durumu` alanına yazılır ve iş akışı loguna özet basılır.
"""

from __future__ import annotations

import logging
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field

log = logging.getLogger("gram_altin")

OK = "ok"
ATLANDI = "atlandi"
YEDEK = "yedek"


def gunluk_ayarla(seviye: int = logging.INFO) -> None:
    # Windows konsolu (cp1254) Türkçe/oklu çıktıda hata vermesin
    for akis in (sys.stdout, sys.stderr):
        if hasattr(akis, "reconfigure"):
            akis.reconfigure(encoding="utf-8", errors="replace")
    logging.basicConfig(
        level=seviye,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )


@dataclass
class KaynakDurumu:
    durumlar: dict[str, str] = field(default_factory=dict)
    hatalar: dict[str, str] = field(default_factory=dict)

    @contextmanager
    def kaynak(self, ad: str) -> Iterator[None]:
        """Kaynak hatasını yakalar, kaydeder ve hattın sürmesine izin verir."""
        try:
            yield
        except Exception as e:  # noqa: BLE001 — bilinçli: tek kaynak tüm hattı düşürmez
            self.durumlar[ad] = ATLANDI
            self.hatalar[ad] = f"{type(e).__name__}: {e}"[:500]
            log.error("Kaynak atlandı: %s — %s", ad, self.hatalar[ad])
        else:
            self.durumlar.setdefault(ad, OK)

    def isaretle(self, ad: str, durum: str, aciklama: str | None = None) -> None:
        self.durumlar[ad] = durum
        if aciklama:
            self.hatalar[ad] = aciklama

    @property
    def hepsi_basarisiz(self) -> bool:
        return bool(self.durumlar) and all(d == ATLANDI for d in self.durumlar.values())

    def ozet(self) -> str:
        satirlar = ["Kaynak durumu özeti:"]
        for ad, d in sorted(self.durumlar.items()):
            ek = f" ({self.hatalar[ad]})" if ad in self.hatalar else ""
            satirlar.append(f"  - {ad}: {d}{ek}")
        return "\n".join(satirlar)
