"""GDELT çalışma modu kararı (ağ yok)."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from ml.pipeline.actor_watch import gdelt_calissin_mi


def _t(dk: int) -> datetime:
    return datetime(2026, 12, 14, 9, dk, tzinfo=UTC)


@pytest.mark.parametrize(
    ("mod", "dk", "beklenen"),
    [
        ("otomatik", 5, True),
        ("otomatik", 0, True),
        ("otomatik", 29, True),
        ("otomatik", 30, False),
        ("otomatik", 35, False),
        ("her", 35, True),
        ("her", 5, True),
        ("yok", 5, False),
        ("yok", 35, False),
    ],
)
def test_gdelt_modu(mod, dk, beklenen):
    calissin, not_ = gdelt_calissin_mi(mod, _t(dk))
    assert calissin is beklenen
    assert not_
