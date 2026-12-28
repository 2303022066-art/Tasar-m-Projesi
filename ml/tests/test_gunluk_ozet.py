"""Günlük özet: metin, konu mesajı ve tahmin başına tek gönderim (ağsız, DB'siz)."""

from __future__ import annotations

import math
from datetime import date

from ml.notify import gunluk_ozet as go

PZT = date(2026, 12, 28)
SATIR = (7, PZT, math.log(5941 / 6033), math.log(6151 / 6033), 6033.0)


class Sahte:
    """Hem bağlantı hem imleç."""

    def __init__(self, satir=SATIR, dolu=False):
        self.satir, self.dolu, self.yazilan, self.commit_sayisi = satir, dolu, [], 0

    def cursor(self):
        return self

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def execute(self, sql, params=None):
        if sql.startswith("SELECT"):
            self._son = self.satir
        else:
            self.yazilan.append((sql, params))
            self._son = None if self.dolu else (99,)

    def fetchone(self):
        return self._son

    def commit(self):
        self.commit_sayisi += 1


def test_metin():
    m = go.ozet_metni(PZT, 6033.0, SATIR[2], SATIR[3])
    assert m == (
        "28 Aralık için gram altında beklenen aralık 5.941 – 6.151 TL (son kapanış 6.033 TL). "
        "Yatırım tavsiyesi değildir."
    )


def test_konuya_tek_mesaj_ve_kayit_once_commit():
    b, giden = Sahte(), []

    def gonderici(m):
        assert b.commit_sayisi == 1  # önce kayıt kalıcı olur
        giden.append(m["message"])
        return 200, {}

    assert go.ozet_gonder(b, gonderici, PZT).startswith("gönderildi")
    assert len(giden) == 1 and giden[0]["topic"] == "gunluk_ozet" and "token" not in giden[0]
    assert giden[0]["data"] == {"tur": "tahmin"}  # bildirimdenRota → /tahmin
    # alici_sayisi 1 yazılır: olay giden kutusu (alici_sayisi = 0) bu kaydı herkese göndermesin
    assert "alici_sayisi) VALUES (%s, %s, %s, %s, 1)" in b.yazilan[0][0]


def test_tekrar_bayat_ve_kuru():
    def olmaz(m):
        raise AssertionError("gönderilmemeli")

    assert "zaten" in go.ozet_gonder(Sahte(dolu=True), olmaz, PZT)
    b = Sahte()
    assert "bayat" in go.ozet_gonder(b, olmaz, date(2026, 12, 29)) and b.yazilan == []
    assert go.ozet_gonder(Sahte(satir=None), olmaz, PZT) == "tahmin yok"
    k = Sahte()
    assert go.ozet_gonder(k, None, PZT).startswith("kuru") and k.yazilan[0][1][2] is True


def test_fcm_hatasi_bildirilir():
    assert go.ozet_gonder(Sahte(), lambda m: (503, None), PZT) == "FCM hatası: HTTP 503"
