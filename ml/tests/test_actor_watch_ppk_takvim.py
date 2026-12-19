"""TCMB PPK takvim tetikleyicisi (saf seçim fonksiyonu)."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

from ml.common.zaman import TSI
from ml.pipeline.actor_watch import PPK_KAYNAK, ppk_takvim_secimi

URL = "https://www.tcmb.gov.tr/.../PPK/2027"


def _toplanti(gun: date, saat: int = 14):
    zaman = datetime(gun.year, gun.month, gun.day, saat, 0, tzinfo=TSI)
    return (gun, zaman, f"TCMB PPK toplantısı faiz kararı ({gun})", URL)


def test_saati_gecmis_toplanti_aday_olur():
    gun = date(2027, 1, 21)
    simdi = datetime(2027, 1, 21, 15, 0, tzinfo=TSI).astimezone(UTC)
    [h] = ppk_takvim_secimi([_toplanti(gun)], set(), set(), simdi)
    assert h.kaynak == PPK_KAYNAK
    assert h.yayin_zamani == datetime(2027, 1, 21, 11, 0, tzinfo=UTC)  # 14.00 TSİ
    assert h.url == f"{URL}#2027-01-21"  # yıllık sayfa, toplantı başına ayrı
    assert h.dil == "tr"


def test_saati_gelmemis_toplanti_beklenir():
    gun = date(2027, 1, 21)
    simdi = datetime(2027, 1, 21, 13, 59, tzinfo=TSI)
    assert ppk_takvim_secimi([_toplanti(gun)], set(), set(), simdi) == []


def test_haberi_veya_olayi_olan_gun_tekrarlanmaz():
    gun = date(2027, 1, 21)
    simdi = datetime(2027, 1, 22, 9, 0, tzinfo=TSI)
    assert ppk_takvim_secimi([_toplanti(gun)], {gun}, set(), simdi) == []
    assert ppk_takvim_secimi([_toplanti(gun)], set(), {gun}, simdi) == []


def test_pencere_disindaki_eski_toplanti_alinmaz():
    gun = date(2027, 1, 21)
    simdi = datetime(2027, 1, 21, 14, 0, tzinfo=TSI) + timedelta(days=4)
    assert ppk_takvim_secimi([_toplanti(gun)], set(), set(), simdi, gun=3) == []


def test_zamani_bos_kayit_atlanir():
    gun = date(2027, 1, 21)
    simdi = datetime(2027, 1, 22, tzinfo=TSI)
    assert ppk_takvim_secimi([(gun, None, "PPK", URL)], set(), set(), simdi) == []
