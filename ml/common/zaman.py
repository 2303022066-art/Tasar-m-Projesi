"""Zaman yardımcıları (TSİ)."""

from __future__ import annotations

from datetime import date, datetime
from zoneinfo import ZoneInfo

TSI = ZoneInfo("Europe/Istanbul")


def bugun_tsi(simdi: datetime | None = None) -> date:
    """TSİ'ye göre bugünün tarihi.

    Piyasa yazıcıları yalnızca `tarih < bugun_tsi()` olan barları yazar: bugünün barı henüz
    kesinleşmemiş (gün içi) olabilir ve kesinleşmemiş bilgi hiçbir satıra girmemelidir.
    """
    return (simdi or datetime.now(TSI)).astimezone(TSI).date()
