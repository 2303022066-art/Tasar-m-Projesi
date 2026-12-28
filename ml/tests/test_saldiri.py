"""Saldırı sonrası yön: katalog, ölçüm penceresi, sızıntı, metinler, canlı fiyat."""

from __future__ import annotations

from datetime import UTC, datetime

import numpy as np
import pandas as pd
import pytest

from ml.events import saldiri as sl
from ml.events.templates import gelisme_metni, saldiri_yorumu

GUNLER = pd.bdate_range("2024-01-01", "2024-12-31")


def _seri(gram: np.ndarray | None = None) -> pd.DataFrame:
    n = len(GUNLER)
    # Sıradan gün: bir gün yukarı, bir gün aşağı (taban %50)
    g = np.cumsum(np.where(np.arange(n) % 2 == 0, 0.01, -0.01)) if gram is None else gram
    return pd.DataFrame({"GRAM": g, "ONS": g, "DXY": np.linspace(0, 0.1, n)}, index=GUNLER)


def _olaylar(anlar: list[str]) -> pd.DataFrame:
    return pd.DataFrame(
        {"an": pd.to_datetime(anlar), "baslik": "Saldırı", "kapsam": "sinirli"}
    ).astype({"an": "datetime64[ns]"})


SON = datetime(2025, 1, 1, tzinfo=UTC)


def test_katalog():
    d = sl.liste()
    assert len(d) >= 40 and d["an"].is_unique and d["an"].is_monotonic_increasing
    assert set(d["kapsam"]) == {"sinirli", "genis"}
    assert d["kaynak_url"].str.startswith("https://").all()
    assert d["baslik"].str.len().max() <= 80


def test_pencere_haberden_onceki_kapanistan_sonraki_ilk_kapanisa():
    s = _seri(np.arange(len(GUNLER)) / 100)  # her gün +0,01
    # Çarşamba 10.00 UTC: salı kapanışı → çarşamba kapanışı
    t = sl.tepkiler(s, SON, _olaylar(["2024-03-06T10:00"]))
    assert t["GRAM_1"][0] == pytest.approx(0.01) and t["GRAM_5"][0] == pytest.approx(0.05)
    # Kapanışa 1 saat kala: aynı günün kapanışı tepki sayılmaz
    assert sl.tepkiler(s, SON, _olaylar(["2024-03-06T21:00"]))["GRAM_1"][0] == pytest.approx(0.02)
    # Cumartesi: cuma kapanışı → pazartesi kapanışı
    assert sl.tepkiler(s, SON, _olaylar(["2024-03-09T03:00"]))["GRAM_1"][0] == pytest.approx(0.01)


def test_ayni_kapanisa_denk_gelen_saldirilar_tek_ornek():
    t = sl.tepkiler(_seri(), SON, _olaylar(["2024-03-09T03:00", "2024-03-10T03:00"]))
    assert len(t) == 1


def test_sonuclanmamis_saldiri_ve_gelecek_sayilmaz():
    o = _olaylar(["2024-03-06T10:00"])
    assert sl.tepkiler(_seri(), datetime(2024, 3, 6, 21, tzinfo=UTC), o).empty
    t = sl.tepkiler(_seri(), datetime(2024, 3, 7, 8, tzinfo=UTC), o)
    assert np.isfinite(t["GRAM_1"][0]) and np.isnan(t["GRAM_5"][0])


def _degerlendir(yukari: int, n: int) -> dict | None:
    """n saldırının `yukari` tanesinde ilk gün yükseliş olan yapay seri."""
    s = _seri()
    artan = [g for i, g in enumerate(GUNLER[2:200], 2) if i % 2 == 0][::4]
    azalan = [g for i, g in enumerate(GUNLER[2:200], 2) if i % 2 == 1][1::4]
    gunler = artan[:yukari] + azalan[: n - yukari]
    return sl.degerlendir(s, SON, _olaylar([f"{g:%Y-%m-%d}T10:00" for g in sorted(gunler)]))


def test_yon_yalniz_belirgin_ayrismada():
    assert _degerlendir(5, 5) is None  # örnek az
    assert _degerlendir(10, 20)["yon"] is None
    assert _degerlendir(18, 20)["yon"] == "yukari"
    assert _degerlendir(2, 20)["yon"] == "asagi"


def test_bildirim_metni_yon_dayanak_ve_piyasa():
    d = _degerlendir(18, 20)
    m = gelisme_metni("Küba", d, {"ons": -0.012, "dxy": 0.004})
    assert "zayıf yukarı eğilim" in m and "20 benzer saldırıdan 18 tanesinde" in m
    assert "%90, sıradan günde %50" in m
    assert "dolar güçleniyor (+%0,4), ons altın düşüyor (-%1,2)" in m
    assert "tersine gidiyor" in m and m.endswith("Yatırım tavsiyesi değildir.")
    ayni = gelisme_metni("Küba", d, {"ons": 0.012, "dxy": -0.004})
    assert "ons altın +%1,2, dolar endeksi -%0,4" in ayni and "tersine" not in ayni
    # Tekrar denetimi iki noktaya kadarki kısma bakar: her biçimde aynı kalmalı
    assert m.split(":")[0] == gelisme_metni("Küba").split(":")[0]


def test_yon_yoksa_egilim_yazilmaz():
    d = _degerlendir(10, 20)
    for m in (gelisme_metni("Küba", d), saldiri_yorumu(d)):
        assert "belirgin bir yön oluşmadı" in m and "eğilim" not in m


def test_olay_sayfasi_metni_ve_motor_bicimi():
    d = _degerlendir(18, 20)
    m = saldiri_yorumu(d)
    assert "Dayanak" in m and "5 işlem günü sonunda" in m and "{" not in m
    s = sl.motor_sonucu(d, 5, 8)
    assert [u["ufuk_gun"] for u in s["ufuklar"]] == [1, 5]
    assert s["ufuklar"][0]["yon_orani"] == pytest.approx(0.9)
    assert len(s["benzer_olaylar"]) == 5
    tarihler = [b["tarih"] for b in s["benzer_olaylar"]]
    assert tarihler == sorted(tarihler, reverse=True)


def test_saldiri_olayi_yalniz_haberden_acilan_gercek_saldiri():
    assert sl.saldiri_olayi_mi(
        sl.TUR, "gdelt", "Gold Tumbles After Trump Announces Strikes On Cuba"
    )
    assert not sl.saldiri_olayi_mi(sl.TUR, "gpr", "US strikes Cuba")
    assert not sl.saldiri_olayi_mi(sl.TUR, "gdelt", "Israel warns of war")


def test_canli_degisim_onceki_kapanisa_gore_ve_bayat_veri_yok():
    ny = "America/New_York"
    gunluk = pd.Series(
        [100.0, 90.0, 97.0],  # perşembe, pazar akşamı yarım kaydı, pazartesi (sürüyor)
        index=pd.DatetimeIndex(["2026-12-24", "2026-12-27", "2026-12-28"]).tz_localize(ny),
    )
    dk = pd.Series([99.0, 98.0], index=pd.to_datetime(["2026-12-28 03:00", "2026-12-28 03:15"]))
    dk.index = dk.index.tz_localize(ny)
    simdi = datetime(2026, 12, 28, 8, 20, tzinfo=UTC)
    assert sl.canli_degisim(dk, gunluk, simdi) == pytest.approx(-0.02)
    assert sl.canli_degisim(dk, gunluk, datetime(2026, 12, 28, 12, tzinfo=UTC)) is None
    # Pazartesi 18.00'den sonra açılan salı seansı pazartesi kapanışına göre ölçülür
    dk.index = pd.to_datetime(["2026-12-28 18:15", "2026-12-28 18:30"]).tz_localize(ny)
    assert sl.canli_degisim(dk, gunluk, datetime(2026, 12, 28, 23, 40, tzinfo=UTC)) == (
        pytest.approx(98 / 97 - 1)
    )
