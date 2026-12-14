"""tcmb_karar testleri: ağ yok. Fixture, 2026-12-14'te EVDS TP.APIFON4'ten kaydedilmiş küçük
pencerelerdir (karar öncesi/sonrası günler) ve config/katalog/tcmb_ppk.csv yönleriyle eşleşir."""

from __future__ import annotations

from datetime import UTC, date, datetime

import pandas as pd
import pytest

from ml.events import tcmb_karar as tk

# karar tarihi → (EVDS gözlemleri, beklenen yön [katalog])
_K = {
    "2026-01-22": (
        {"01-20": 38.0, "01-21": 38.0, "01-22": 38.0, "01-23": 37.3, "01-26": 37.01},
        tk.INDIRIM,
    ),
    "2026-03-12": (
        {"03-10": 40.0, "03-11": 40.0, "03-12": 40.0, "03-13": 40.0, "03-16": 40.0},
        tk.SABIT,
    ),
    "2026-04-22": ({"04-20": 40.0, "04-21": 40.0, "04-22": 40.0, "04-24": 40.0}, tk.SABIT),
    "2026-06-11": ({"06-09": 40.0, "06-10": 40.0, "06-11": 40.0, "06-12": 40.0}, tk.SABIT),
    "2026-09-10": (
        {"09-08": 37.0, "09-09": 37.0, "09-10": 37.09, "09-11": 37.0, "09-14": 37.0},
        tk.SABIT,
    ),
    "2026-10-22": (
        {"10-20": 37.0, "10-21": 37.0, "10-22": 37.0, "10-23": 36.04, "10-26": 36.0},
        tk.INDIRIM,
    ),
    "2026-12-10": (
        {"12-08": 39.0, "12-09": 39.0, "12-10": 39.0, "12-11": 39.0, "12-14": 39.0},
        tk.SABIT,
    ),
}


def _seri(d: dict[str, float], yil: int = 2026) -> pd.Series:
    return pd.Series({date.fromisoformat(f"{yil}-{k}"): v for k, v in d.items()}, dtype=float)


@pytest.mark.parametrize("tarih", list(_K))
def test_katalog_yonleri_yeniden_uretilir(tarih):
    gozlem, beklenen = _K[tarih]
    assert tk.karar_yonu(_seri(gozlem), date.fromisoformat(tarih)) == beklenen


def test_artirim():
    s = _seri({"05-06": 40.0, "05-07": 40.0, "05-08": 42.0, "05-11": 42.0})
    assert tk.karar_yonu(s, date(2026, 5, 7)) == tk.ARTIRIM
    assert tk.karar_degisimi(s, date(2026, 5, 7)) == pytest.approx(2.0)


def test_henuz_yayimlanmadi():
    # karar gününden sonra gözlem yok → None (EVDS henüz güncellenmedi)
    s = _seri({"12-08": 39.0, "12-09": 39.0, "12-10": 39.0})
    assert tk.karar_yonu(s, date(2026, 12, 10)) is None
    assert tk.karar_yonu(pd.Series(dtype=float), date(2026, 12, 10)) is None


def test_onceki_gozlem_yok():
    assert tk.karar_yonu(_seri({"12-11": 39.0}), date(2026, 12, 10)) is None


def test_ppk_adaylari_secimi():
    simdi = datetime(2026, 12, 14, 6, 0, tzinfo=UTC)
    df = pd.DataFrame(
        {
            "id": [1, 2, 3, 4],
            "tur_id": [None, None, 7, None],
            "yayin_zamani": pd.to_datetime(
                ["2026-12-10 11:00", "2026-12-11 08:00", "2026-12-13 09:00", "2026-12-09 11:59"],
                utc=True,
            ),
        }
    )
    # 1: tur boş, 4 gün önce → dışarıda; 2: 3 günden az → içeride; 3: tur dolu; 4: eski
    assert list(tk.ppk_adaylari(df, simdi)["id"]) == [2]
    assert tk.ppk_adaylari(df.iloc[0:0], simdi).empty


def test_baslik_uret():
    assert tk.baslik_uret(tk.ARTIRIM, 2.0, 36.0) == (
        "TCMB politika faizini 200 baz puan artırdı (bir hafta vadeli repo faizi %38,00)"
    )
    assert "100 baz puan indirdi" in tk.baslik_uret(tk.INDIRIM, -0.96, None)
    assert tk.baslik_uret(tk.SABIT, 0.0, 36.0).endswith("%36,00 düzeyinde sabit tuttu")
    assert tk.seviye_cikar("TCMB ... faizi %36,00)") == 36.0
    assert tk.seviye_cikar("seviye yok") is None
