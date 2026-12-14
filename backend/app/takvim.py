"""TR iş günü takvimi ve bayatlık (guncel_degil) kuralı."""

from datetime import date, datetime, timedelta

import holidays

from app.sabitler import TSI, YAYIN_SON_SAAT

_TATILLER = holidays.country_holidays("TR")


def is_gunu_mu(gun: date) -> bool:
    return gun.weekday() < 5 and gun not in _TATILLER


def bugun_tsi(simdi: datetime | None = None) -> date:
    simdi = simdi or datetime.now(TSI)
    return simdi.astimezone(TSI).date()


def beklenen_son_is_gunu(simdi: datetime | None = None) -> date:
    """D = (şimdi TSİ - 9 saat).date(); beklenen = D'den kesin önceki son TR iş günü."""
    simdi = simdi or datetime.now(TSI)
    d = (simdi.astimezone(TSI) - timedelta(hours=YAYIN_SON_SAAT)).date()
    gun = d - timedelta(days=1)
    while not is_gunu_mu(gun):
        gun -= timedelta(days=1)
    return gun


def guncel_degil(son_tarih: date | None, simdi: datetime | None = None) -> bool:
    if son_tarih is None:
        return True
    return son_tarih < beklenen_son_is_gunu(simdi)
