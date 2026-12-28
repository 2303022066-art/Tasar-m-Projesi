"""olay_isle testleri: DB'siz parçalar + geri alınan işlemde DB testi."""

from __future__ import annotations

import os
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
import yaml

from ml.events import olay_isle as oi
from ml.events.event_engine import MotorAyar, motor
from ml.features.calendar_align import tr_is_gunleri

KOK = Path(__file__).resolve().parents[2]
TURLER = {"fed_faiz_indirimi": "parasal_gevseme", "fed_faiz_artirimi": "parasal_sikilasma"}


def _fiyat() -> pd.Series:
    t = tr_is_gunleri("2023-01-02", "2024-12-31")
    rng = np.random.default_rng(3)
    return pd.Series(100 * np.exp(np.cumsum(rng.normal(0, 0.01, len(t)))), index=t)


def _katalog(takvim, n=20) -> pd.DataFrame:
    idx = takvim[10 : 10 + n * 15 : 15]
    return pd.DataFrame(
        {
            "id": range(1, len(idx) + 1),
            "tur_kod": "fed_faiz_indirimi",
            "aktor_kod": "fed",
            "tarih": idx,
            "etkili_tarih": idx,
            "baslik": [f"olay {i}" for i in range(len(idx))],
        }
    )


def _ayar() -> MotorAyar:
    return MotorAyar(8, (0.1, 0.5, 0.9), 3, True, 2, {"parasal_gevseme": True}, 0.55)


def test_fiyat_indeksi_gelecege_uzar():
    f = _fiyat().iloc[:-5]  # son 5 günü at
    son = f.index[-1]
    uzun = oi.fiyat_indeksi_uzat(f, son + pd.Timedelta(days=10))
    assert uzun.index[-1] > son + pd.Timedelta(days=10)
    assert uzun.loc[:son].notna().all()
    assert uzun.loc[son + pd.Timedelta(days=1) :].isna().all()
    assert uzun.index.is_monotonic_increasing and uzun.index.is_unique


def test_canli_olay_gelecek_etkili_tarih_motor_calisir():
    f = _fiyat()
    kat = _katalog(f.index)
    uzun = oi.fiyat_indeksi_uzat(f, f.index[-1])
    gelecek = uzun.index[uzun.index > f.index[-1]][2]  # fiyatı henüz olmayan iş günü
    s = motor(kat, uzun, "fed_faiz_indirimi", "fed", gelecek, _ayar(), TURLER)
    h1 = s["ufuklar"][0]
    assert h1["yeterli_veri"] and h1["ornek_sayisi"] >= 8
    assert 0 <= h1["yon_orani"] <= 1


def test_motor_sonucu_openapi_alanlari():
    api = yaml.safe_load((KOK / "backend" / "openapi.yaml").read_text(encoding="utf-8"))
    sema = api["components"]["schemas"]["MotorSonucu"]
    benzer = api["components"]["schemas"]["BenzerOlay"]
    f = _fiyat()
    kat = _katalog(f.index)
    s = motor(kat, f, "fed_faiz_indirimi", "fed", f.index[-3], _ayar(), TURLER)
    paket = oi.motor_sonucu_bicimle(s)
    assert set(paket) == {"ufuklar", "benzer_olaylar", "kullanilan_tur"}
    for u in paket["ufuklar"]:
        assert set(sema["required"]) <= set(u)
        assert set(u) - {"baskin_kanal"} <= set(sema["properties"])
        assert u["ufuk_gun"] in sema["properties"]["ufuk_gun"]["enum"]
    for b in paket["benzer_olaylar"]:
        assert set(benzer["required"]) <= set(b)
        assert set(b) <= set(benzer["properties"])


def test_etkili_konum_tatilde_sonraki_is_gunu():
    f = _fiyat()
    cumartesi = pd.Timestamp("2024-06-01")
    assert oi._etkili_konum(f, cumartesi) == pd.Timestamp("2024-06-03")


def test_taban_orani_yalniz_onceki_gunler():
    f = _fiyat()
    etkili = f.index[300]
    beklenen = (np.log(f.iloc[:300]).diff().dropna() > 0).mean()
    assert oi.taban_orani(f, etkili) == pytest.approx(beklenen)
    bozuk = f.copy()
    bozuk.iloc[300:] = 1.0  # olay günü ve sonrası sonucu etkilemez
    assert oi.taban_orani(bozuk, etkili) == pytest.approx(beklenen)
    assert oi.taban_orani(f, f.index[100]) is None  # kısa geçmiş


class _TakvimBaglantisi:
    """resmi_karar_mi sorgusunu bellekteki tek toplantıyla yanıtlar."""

    def __init__(self, aktor, zaman):
        self.aktor, self.zaman = aktor, zaman

    def cursor(self):
        return self

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def execute(self, sql, p):
        assert "t.zaman BETWEEN" in sql
        self.sonuc = p[0] == self.aktor and p[1] <= self.zaman <= p[2]

    def fetchone(self):
        return (self.sonuc,)


def test_resmi_karar_yalniz_takvimdeki_toplantidan_sonra():
    from datetime import UTC, datetime, timedelta

    fomc = datetime(2027, 1, 27, 19, 0, tzinfo=UTC)
    b = _TakvimBaglantisi("fed", fomc)
    sonra, once = fomc + timedelta(minutes=5), fomc - timedelta(minutes=5)
    assert oi.resmi_karar_mi(b, "fed_faiz_sabit", "fed", sonra)
    assert oi.resmi_karar_mi(b, "fed_faiz_sabit", "fed", fomc)
    assert not oi.resmi_karar_mi(b, "fed_faiz_sabit", "fed", once)  # karardan önceki söylenti
    assert not oi.resmi_karar_mi(b, "fed_faiz_sabit", "fed", fomc + timedelta(days=3))
    assert not oi.resmi_karar_mi(b, "tcmb_faiz_sabit", "tcmb", sonra)
    assert not oi.resmi_karar_mi(b, "ticaret_tarife_gerilimi", "fed", sonra)
    assert not oi.resmi_karar_mi(b, "fed_faiz_sabit", "fed", None)


@pytest.mark.skipif(not os.environ.get("DATABASE_URL"), reason="DATABASE_URL yok")
def test_db_bildirim_tekrarda_cogalmaz(monkeypatch):
    from ml.common.db import baglan

    # Motor bu testte bildirim kararını zorlar; amaç UNIQUE/ON CONFLICT davranışı.
    monkeypatch.setattr(oi, "bildirim_gerekli", lambda sonuc, ufuk=1: True)
    monkeypatch.setattr(
        oi, "bildirim_metni", lambda tur, sonuc: "Test. Yatırım tavsiyesi değildir."
    )
    with baglan() as conn:
        try:
            with conn.cursor() as cur:
                cur.execute("SELECT id FROM olay_turu WHERE kod = 'fed_faiz_indirimi'")
                tur = cur.fetchone()
                cur.execute("SELECT id FROM aktor WHERE kod = 'fed'")
                aktor = cur.fetchone()
                cur.execute("SELECT max(tarih) FROM gunluk_fiyat")
                son = cur.fetchone()[0]
            if not (tur and aktor and son):
                pytest.skip("referans/fiyat verisi yok")
            gun = son + pd.Timedelta(days=1)
            etkili = oi.tr_is_gunleri(gun, gun + pd.Timedelta(days=7))[0].date()
            with conn.cursor() as cur:
                cur.execute(
                    "INSERT INTO olay (tur_id, aktor_id, tarih, etkili_tarih, baslik, kaynak, "
                    "onemli) VALUES (%s, %s, %s, %s, 'TEST olay', 'test', TRUE) RETURNING id",
                    (tur[0], aktor[0], gun, etkili),
                )
                olay_id = cur.fetchone()[0]
            ilk = oi.olay_isle(conn, olay_id, kuru=True)
            ikinci = oi.olay_isle(conn, olay_id, kuru=True)
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT count(*), bool_and(kuru_calistirma) FROM bildirim_log "
                    "WHERE olay_id = %s",
                    (olay_id,),
                )
                adet, kuru = cur.fetchone()
                cur.execute(
                    "SELECT motor_sonucu IS NOT NULL, etki_yorumu FROM olay WHERE id=%s", (olay_id,)
                )
                var, yorum = cur.fetchone()
            assert ilk["bildirim_loglandi"] is True
            assert ikinci["bildirim_loglandi"] is False
            assert adet == 1 and kuru is True
            assert var and yorum
        finally:
            conn.rollback()
