"""Olay motoru testleri (yapay katalog ve fiyat; fixture'lar yalnızca burada)."""

from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import pytest

from ml.events.event_engine import (
    MotorAyar,
    bildirim_gerekli,
    etkili_tarih,
    motor,
    yorum_yonu,
)
from ml.features.calendar_align import tr_is_gunleri

NY, IST = ZoneInfo("America/New_York"), ZoneInfo("Europe/Istanbul")
TURLER = {
    "fed_faiz_indirimi": "parasal_gevseme",
    "tcmb_faiz_indirimi": "parasal_gevseme",
    "abd_makro_beklenti_alti": "abd_makro",
    "abd_makro_beklenti_ustu": "abd_makro",
}


@pytest.fixture(scope="module")
def takvim() -> pd.DatetimeIndex:
    return tr_is_gunleri("2020-01-01", "2021-12-31")


@pytest.fixture(scope="module")
def fiyat(takvim) -> pd.Series:
    rng = np.random.default_rng(1)
    return pd.Series(100 * np.exp(np.cumsum(rng.normal(0, 0.01, len(takvim)))), index=takvim)


def _ayar(**k) -> MotorAyar:
    a = dict(
        min_ornek=8,
        kantiller=(0.1, 0.5, 0.9),
        en_yakin=3,
        aktor_oncelikli=True,
        pay=2,
        birlestirme={"parasal_gevseme": True, "abd_makro": False},
        yon_esigi=0.55,
    )
    a.update(k)
    return MotorAyar(**a)


def _katalog(takvim, adetler: dict[str, int], aktor="fed") -> pd.DataFrame:
    satirlar, i = [], 0
    for tur, n in adetler.items():
        for j in range(n):
            t = takvim[20 + 15 * j + (7 if tur.startswith("tcmb") else 0)]
            satirlar.append(
                {
                    "id": i,
                    "tur_kod": tur,
                    "aktor_kod": aktor if tur.startswith("fed") else "tcmb",
                    "tarih": t,
                    "etkili_tarih": t,
                    "baslik": f"{tur} {j}",
                }
            )
            i += 1
    return pd.DataFrame(satirlar)


# --------------------------------------------------------------------------- t_b


def test_fomc_aksam_karari_ertesi_is_gunune_aittir(takvim):
    # 2020-07-29 Çarşamba 14:00 ET = 21:00 TSİ → 30 Temmuz
    t = etkili_tarih(datetime(2020, 7, 29, 14, 0, tzinfo=NY), takvim)
    assert t == pd.Timestamp("2020-07-30")


def test_tcmb_ogle_karari_ayni_gune_aittir(takvim):
    t = etkili_tarih(datetime(2020, 9, 24, 14, 0, tzinfo=IST), takvim)
    assert t == pd.Timestamp("2020-09-24")


def test_cuma_aksami_ve_tatil_oncesi_olay_sonraki_is_gunune(takvim):
    # Cuma 22:00 TSİ → Pazartesi
    assert etkili_tarih(datetime(2020, 10, 9, 22, 0, tzinfo=IST), takvim) == pd.Timestamp(
        "2020-10-12"
    )
    # Cumartesi gündüz → Pazartesi
    assert etkili_tarih(datetime(2020, 10, 10, 10, 0, tzinfo=IST), takvim) == pd.Timestamp(
        "2020-10-12"
    )
    # 28 Ekim 2021 akşamı → 29 Ekim tatil → 1 Kasım Pazartesi
    assert etkili_tarih(datetime(2021, 10, 28, 20, 0, tzinfo=IST), takvim) == pd.Timestamp(
        "2021-11-01"
    )


def test_saat_dilimsiz_olay_reddedilir(takvim):
    with pytest.raises(ValueError):
        etkili_tarih(datetime(2020, 7, 29, 14, 0), takvim)


# --------------------------------------------------------------------------- B kümesi


def test_yeterli_ornekte_kendi_turu_kullanilir(takvim, fiyat):
    kat = _katalog(takvim, {"fed_faiz_indirimi": 12})
    s = motor(kat, fiyat, "fed_faiz_indirimi", "fed", takvim[400], _ayar(), TURLER)
    u1 = s["ufuklar"][0]
    assert u1["yeterli_veri"] and u1["kullanilan_tur"] == "fed_faiz_indirimi"
    assert not u1["ust_tur_kullanildi"] and u1["ornek_sayisi"] == 12
    assert u1["alt_sinir"] <= u1["tipik"] <= u1["ust_sinir"]
    # Değerler elle yeniden hesaplanır
    r = [np.log(fiyat.iloc[20 + 15 * j + 1] / fiyat.iloc[20 + 15 * j]) for j in range(12)]
    assert u1["yon_orani"] == pytest.approx(np.mean(np.array(r) > 0))
    assert u1["tipik"] == pytest.approx(np.quantile(r, 0.5))


def test_az_ornekte_ust_ture_gecilir(takvim, fiyat):
    kat = _katalog(takvim, {"fed_faiz_indirimi": 3, "tcmb_faiz_indirimi": 9})
    s = motor(kat, fiyat, "fed_faiz_indirimi", "fed", takvim[400], _ayar(), TURLER)
    u1 = s["ufuklar"][0]
    assert u1["yeterli_veri"] and u1["ust_tur_kullanildi"]
    assert u1["kullanilan_tur"] == "parasal_gevseme" and u1["ornek_sayisi"] == 12
    # Aynı aktörün (fed) örnekleri en yakın listede önce gelir
    assert [b["baslik"].split()[0] for b in s["benzer_olaylar"]] == ["fed_faiz_indirimi"] * 3


def test_birlestirme_kapaliysa_yeterli_veri_yok(takvim, fiyat):
    kat = _katalog(takvim, {"abd_makro_beklenti_alti": 5, "abd_makro_beklenti_ustu": 20})
    s = motor(kat, fiyat, "abd_makro_beklenti_alti", None, takvim[450], _ayar(), TURLER)
    for u in s["ufuklar"]:
        assert not u["yeterli_veri"] and u["yon_orani"] is None
        assert u["kullanilan_tur"] == "abd_makro_beklenti_alti"
    assert not bildirim_gerekli(s)


def test_ust_turde_de_az_ornek_yeterli_veri_yok(takvim, fiyat):
    kat = _katalog(takvim, {"fed_faiz_indirimi": 3, "tcmb_faiz_indirimi": 2})
    s = motor(kat, fiyat, "fed_faiz_indirimi", "fed", takvim[400], _ayar(), TURLER)
    u1 = s["ufuklar"][0]
    assert not u1["yeterli_veri"] and u1["ust_tur_kullanildi"] and u1["ornek_sayisi"] == 5
    assert not bildirim_gerekli(s)


def test_yalnizca_gecmis_ve_gerceklesmis_ornekler(takvim, fiyat):
    """Gelecekteki ve getirisi henüz gerçekleşmemiş örnekler B'ye giremez."""
    kat = _katalog(takvim, {"fed_faiz_indirimi": 20})  # konumlar 20, 35, ..., 305
    e = 20 + 15 * 10  # 11. örneğin günü (konum 170)
    s = motor(kat, fiyat, "fed_faiz_indirimi", "fed", takvim[e], _ayar(), TURLER)
    u1, u5 = s["ufuklar"]
    # h=1: konum + 1 <= 170 - 2 → konum <= 167 → ilk 10 örnek (20..155)
    assert u1["ornek_sayisi"] == 10
    # Olayın kendisi (konum 170) ve sonrası yok; h=5: konum <= 163 → yine 10
    assert u5["ornek_sayisi"] == 10
    # Hemen önceki örnek getirisi gerçekleşmemişse dışlanır: e = 157 → 155 + 1 > 155 → 9 örnek
    s2 = motor(kat, fiyat, "fed_faiz_indirimi", "fed", takvim[157], _ayar(), TURLER)
    assert s2["ufuklar"][0]["ornek_sayisi"] == 9
    assert s2["ufuklar"][1]["ornek_sayisi"] == 9
    for b in s["benzer_olaylar"]:
        assert pd.Timestamp(b["tarih"]) < takvim[e]


def test_gelecek_fiyatlar_sonucu_degistirmez(takvim, fiyat):
    kat = _katalog(takvim, {"fed_faiz_indirimi": 20})
    e = takvim[200]
    a = motor(kat, fiyat, "fed_faiz_indirimi", "fed", e, _ayar(), TURLER)
    bozuk = fiyat.copy()
    bozuk[bozuk.index >= e - pd.offsets.BDay(1)] *= 5
    b = motor(kat, bozuk, "fed_faiz_indirimi", "fed", e, _ayar(), TURLER)
    assert a == b


def test_yorum_yonu_ve_bildirim(takvim, fiyat):
    assert yorum_yonu(0.6, 0.55) == "yukari"
    assert yorum_yonu(0.4, 0.55) == "asagi"
    assert yorum_yonu(0.5, 0.55) == "belirsiz"
    assert yorum_yonu(None, 0.55) == "belirsiz"
    sonuc = {
        "ufuklar": [{"ufuk_gun": 1, "yeterli_veri": True, "ornek_sayisi": 11, "yon_orani": 8 / 11}]
    }
    assert bildirim_gerekli(sonuc)
    sonuc["ufuklar"][0]["yon_orani"] = 0.6
    assert not bildirim_gerekli(sonuc)
