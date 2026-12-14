"""Veri çekme modüllerinin orkestratör (ml.ingest.calistir) sözleşmesi."""

from __future__ import annotations

import importlib
import inspect

import pytest

MODULLER = ["market", "fred", "gpr", "tcmb_evds", "gram"]


@pytest.mark.parametrize("ad", MODULLER)
def test_modul_sozlesmesi(ad):
    mod = importlib.import_module(f"ml.ingest.{ad}")
    assert list(inspect.signature(mod.cek).parameters) == [
        "conn",
        "baslangic",
        "bitis",
        "durum",
    ]
    zorunlu = [
        p
        for p in inspect.signature(mod.varsayilan_baslangic).parameters.values()
        if p.default is inspect.Parameter.empty
    ]
    assert [p.name for p in zorunlu] == ["conn"], "orkestratör yalnızca conn geçirir"
    assert callable(mod.main)
