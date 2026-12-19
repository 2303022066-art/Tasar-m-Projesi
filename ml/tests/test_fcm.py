"""FCM giden kutusu: mesaj biçimi, geçersiz belirteç ayrımı, gönderim akışı (ağsız, DB'siz)."""

from __future__ import annotations

from ml.notify import fcm
from ml.notify.fcm import Bekleyen, bekleyenleri_gonder, gecersiz_belirtec_mi, mesaj_govdesi


class SahteImlec:
    def __init__(self, db):
        self.db = db
        self.rowcount = 0
        self._son = []

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def execute(self, sql, params=None):
        self.db.sorgular.append((sql, params))
        if sql.startswith("SELECT id, olay_id"):
            self._son = self.db.bekleyen
        elif sql.startswith("SELECT bildirim_belirteci"):
            self._son = [(t,) for t in self.db.cihazlar]
        elif sql.startswith("DELETE FROM cihaz"):
            silinen = [t for t in self.db.cihazlar if t in params[0]]
            self.db.cihazlar = [t for t in self.db.cihazlar if t not in params[0]]
            self.rowcount = len(silinen)

    def fetchall(self):
        return self._son


class SahteBaglanti:
    def __init__(self, bekleyen, cihazlar):
        self.bekleyen = bekleyen
        self.cihazlar = list(cihazlar)
        self.sorgular = []

    def cursor(self):
        return SahteImlec(self)

    def guncellemeler(self):
        return [p for s, p in self.sorgular if s.startswith("UPDATE bildirim_log")]


T1, T2, T3 = ("a" * 30, "b" * 30, "c" * 30)


def test_mesaj_govdesi_mobil_rota_ile_uyumlu():
    m = mesaj_govdesi(T1, Bekleyen(7, 42, None, "Geçmiş 9 benzer olaydan..."))["message"]
    assert m["token"] == T1
    assert m["data"] == {"tur": "olay", "olay_id": "42"}  # bildirimdenRota → /olay/42
    assert m["notification"]["body"].startswith("Geçmiş 9")
    assert all(isinstance(v, str) for v in m["data"].values())  # FCM data yalnızca string
    assert m["notification"]["title"] == fcm.BASLIK
    t = mesaj_govdesi(T1, Bekleyen(8, None, 5, "x"))["message"]
    assert t["data"] == {"tur": "tahmin"}  # bildirimdenRota → /tahmin
    assert t["notification"]["title"] == fcm.BASLIK_TAHMIN


def test_deneme_metni_yasal_uyari_ve_yon_dili_yok():
    from datetime import date

    m = fcm.deneme_metni(date(2026, 12, 18))
    assert m.startswith("DENEME") and "18.12.2026" in m
    assert m.endswith(fcm.YASAL)
    for yasak in ("al", "sat", "yüksel", "düş"):
        assert f" {yasak} " not in f" {m.lower()} "


class DenemeImlec:
    def __init__(self, tahminler, dolu):
        self.tahminler, self.dolu, self.yazilan, self._son = tahminler, set(dolu), [], None

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def execute(self, sql, params=None):
        if sql.startswith("SELECT id, tarih"):
            self._son = self.tahminler
        elif sql.startswith("INSERT INTO bildirim_log"):
            anahtar = (params[0], params[1])
            if anahtar in self.dolu:
                self._son = None
            else:
                self.dolu.add(anahtar)
                self.yazilan.append(params)
                self._son = (100 + len(self.yazilan),)

    def fetchall(self):
        return self._son

    def fetchone(self):
        return self._son


class DenemeBaglanti:
    def __init__(self, imlec):
        self.imlec = imlec

    def cursor(self):
        return self.imlec


def test_deneme_kaydi_once_h1_sonra_h5_sonra_hata():
    from datetime import date

    import pytest

    d = date(2026, 12, 18)
    im = DenemeImlec([(11, d, 1), (12, d, 5)], dolu=[])
    b = DenemeBaglanti(im)
    assert fcm.deneme_kaydi_yaz(b) == 101 and im.yazilan[-1][:3] == (11, 1, fcm.deneme_metni(d))
    assert fcm.deneme_kaydi_yaz(b) == 102 and im.yazilan[-1][:2] == (12, 5)
    with pytest.raises(RuntimeError, match="zaten kullanıldı"):
        fcm.deneme_kaydi_yaz(b)
    with pytest.raises(RuntimeError, match="tahmin yok"):
        fcm.deneme_kaydi_yaz(DenemeBaglanti(DenemeImlec([], dolu=[])))


def test_gecersiz_belirtec_ayrimi():
    unreg = {"error": {"status": "NOT_FOUND", "details": [{"errorCode": "UNREGISTERED"}]}}
    assert gecersiz_belirtec_mi(404, unreg)
    kotu = {
        "error": {
            "status": "INVALID_ARGUMENT",
            "message": "The registration token is not a valid FCM registration token",
        }
    }  # noqa: E501
    assert gecersiz_belirtec_mi(400, kotu)
    # Geçici ya da belirteçle ilgisiz hatalar silme gerekçesi değildir
    assert not gecersiz_belirtec_mi(500, None)
    assert not gecersiz_belirtec_mi(429, {"error": {"status": "RESOURCE_EXHAUSTED"}})
    baska = {"error": {"status": "INVALID_ARGUMENT", "message": "Invalid JSON payload"}}
    assert not gecersiz_belirtec_mi(400, baska)


def test_gonderim_sayar_ve_olu_belirteci_siler():
    db = SahteBaglanti([(1, 42, None, "mesaj")], [T1, T2, T3])
    unreg = {"error": {"details": [{"errorCode": "UNREGISTERED"}]}}
    yanitlar = {T1: (200, {}), T2: (404, unreg), T3: (503, None)}
    gonderilen = []

    def gonderici(m):
        gonderilen.append(m["message"]["token"])
        return yanitlar[m["message"]["token"]]

    ozet = bekleyenleri_gonder(db, gonderici)
    assert gonderilen == [T1, T2, T3]
    assert ozet == {"kayit": 1, "alici": 3, "basarili": 1, "silinen_belirtec": 1}
    assert db.guncellemeler() == [(3, 1, 1)]  # alici, basarili, id
    assert db.cihazlar == [T1, T3]  # yalnızca UNREGISTERED silinir, 503 kalır


def test_olu_belirtec_sonraki_kayitlara_gonderilmez():
    db = SahteBaglanti([(1, 42, None, "m1"), (2, 43, None, "m2")], [T1, T2])
    gonderilen = []

    def gonderici(m):
        gonderilen.append(m["message"]["token"])
        return (404, None) if m["message"]["token"] == T2 else (200, {})

    bekleyenleri_gonder(db, gonderici)
    assert gonderilen == [T1, T2, T1]


def test_cihaz_yoksa_kayit_bekler():
    db = SahteBaglanti([(1, 42, None, "m")], [])
    ozet = bekleyenleri_gonder(db, lambda m: (200, {}))
    assert ozet["kayit"] == 0
    assert db.guncellemeler() == []  # alici_sayisi 0 kalır → cihaz gelince gönderilir


def test_kuru_modda_gonderim_ve_yazim_yok():
    db = SahteBaglanti([(1, 42, None, "m")], [T1])

    def gonderici(m):
        raise AssertionError("kuru modda gönderilmemeli")

    ozet = bekleyenleri_gonder(db, gonderici, kuru=True)
    assert ozet["basarili"] == 0
    assert db.guncellemeler() == []


def test_servis_hesabi_yoksa_kapali(monkeypatch):
    monkeypatch.delenv("FCM_SERVICE_ACCOUNT_JSON", raising=False)
    monkeypatch.setattr(fcm, "ortam", lambda *a, **k: None)
    assert fcm.gonder_calistir(None, kuru=False) is None
