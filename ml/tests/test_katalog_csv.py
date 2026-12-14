"""config/katalog CSV şema testleri (ağ/DB gerektirmez)."""

from __future__ import annotations

import pandas as pd
import pytest

from ml.events import kaynak_dogrula as kd

DOSYALAR = list(kd.OLAY_DOSYALARI)


@pytest.fixture(scope="module")
def kodlar() -> tuple[set[str], set[str]]:
    return kd.gecerli_kodlar()


@pytest.mark.parametrize("ad", DOSYALAR)
def test_baslik_ve_sema(ad: str) -> None:
    df = kd.oku(kd.KATALOG / ad)
    assert list(df.columns) == kd.SEMA
    assert len(df) > 0


@pytest.mark.parametrize("ad", DOSYALAR)
def test_kodlar_tarihler_tekillik(ad: str, kodlar: tuple[set[str], set[str]]) -> None:
    aktor, turler = kd.OLAY_DOSYALARI[ad]
    df = kd.oku(kd.KATALOG / ad)
    hatalar = kd.sema_dogrula(
        df,
        dosya=ad,
        tur_kodlari=kodlar[0],
        aktor_kodlari=kodlar[1],
        beklenen_aktor=aktor,
        izinli_turler=turler,
    )
    assert hatalar == []


@pytest.mark.parametrize("ad", DOSYALAR)
def test_tarihler_sirali_ve_tekil(ad: str) -> None:
    df = kd.oku(kd.KATALOG / ad)
    t = pd.to_datetime(df["tarih"], format="%Y-%m-%d")
    assert t.is_monotonic_increasing
    assert not df.duplicated(["tarih", "tur_kod", "aktor_kod"]).any()
    assert df["planli"].isin(["true", "false"]).all()


def test_takvim_2027(kodlar: tuple[set[str], set[str]]) -> None:
    df = kd.oku(kd.KATALOG / kd.TAKVIM_DOSYASI)
    assert kd.takvim_dogrula(df, kodlar[1]) == []


def test_fomc_kapsam() -> None:
    df = kd.oku(kd.KATALOG / "fomc.csv")
    t = set(df["tarih"])
    assert {"2020-03-03", "2020-03-15"} <= t  # plansız toplantılar
    sat = df[df["tarih"] == "2020-03-15"].iloc[0]
    assert sat["zaman_yerel"] == "17:00"
    assert sat["planli"] == "false"
    assert df["tarih"].min() >= "2015-01-01" and df["tarih"].max() <= "2026-12-14"


def test_yasakli_kalip_motoru() -> None:
    assert kd.yasakli_mi("Şimdi al fırsatı kaçırma") is not None
    assert kd.yasakli_mi("Fed politika faizini sabit tuttu (hedef aralık %4,75–5,00)") is None
    assert kd.tr_kucuk("İSTANBUL IŞIK") == "istanbul ışık"
