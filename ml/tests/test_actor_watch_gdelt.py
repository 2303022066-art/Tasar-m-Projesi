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


def test_gdelt_makaleleri_dil_ve_baslikta_aktor_suzgeci():
    from ml.pipeline.actor_watch import gdelt_makaleleri

    def m(baslik, dil):
        return {
            "title": baslik,
            "language": dil,
            "url": "https://x",
            "seendate": "20261219T113000Z",
        }

    veri = {
        "articles": [
            m("Fed holds rates steady as Warsh signals patience", "English"),
            m("Merkez Bankası faiz kararını açıkladı", "Turkish"),
            m("Siempre el Bentayga, el restaurante de Gran Canaria", "Spanish"),
            m("Bce lo stipendio di Lagarde vola a 492mila euro", "Italian"),
            m("Local football club wins regional cup", "English"),
            m("", "English"),
        ]
    }
    h = gdelt_makaleleri(veri, "gdelt")
    assert [x.baslik for x in h] == [
        "Fed holds rates steady as Warsh signals patience",
        "Merkez Bankası faiz kararını açıkladı",
    ]
    assert [x.dil for x in h] == ["en", "tr"]
