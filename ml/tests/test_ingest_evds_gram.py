"""EVDS ayrıştırıcı/parçalama/başlık ve gram türetimi testleri (ağ yok)."""

from __future__ import annotations

from datetime import date

import pandas as pd
import pytest

from ml.features.calendar_align import tr_is_gunleri
from ml.ingest import gram, tcmb_evds


def test_ayristir_degisik_bicimler():
    govde = {
        "items": [
            {"Tarih": "02-01-2015", "TP_DK_USD_A_YTL": "2.3300", "TP_DK_EUR_A_YTL": None},
            {"Tarih": "05-01-2015", "TP_DK_USD_A_YTL": "2,3512", "TP_DK_EUR_A_YTL": ""},
            {"Tarih": "06-01-2015", "TP_DK_USD_A_YTL": 2.4, "TP_DK_EUR_A_YTL": "1.234,5"},
            {"Tarih": "07-01-2015", "TP_DK_USD_A_YTL": "null"},
        ]
    }
    s = tcmb_evds.ayristir(govde, ["TP.DK.USD.A.YTL", "TP.DK.EUR.A.YTL"])
    assert s["TP.DK.USD.A.YTL"] == [
        (date(2015, 1, 2), 2.33),
        (date(2015, 1, 5), 2.3512),
        (date(2015, 1, 6), 2.4),
    ]
    assert s["TP.DK.EUR.A.YTL"] == [(date(2015, 1, 6), 1234.5)]


def test_ayristir_aylik_tarih_ayin_ilk_gunu():
    govde = {
        "items": [
            {"Tarih": "2015-1", "TP_MK_KUL_YTL": "85,5"},
            {"Tarih": "2015-12", "TP_MK_KUL_YTL": "90"},
        ]
    }
    s = tcmb_evds.ayristir(govde, ["TP.MK.KUL.YTL"])
    assert s["TP.MK.KUL.YTL"] == [(date(2015, 1, 1), 85.5), (date(2015, 12, 1), 90.0)]


def test_ayristir_beklenmeyen_sekil_sadece_ust_anahtarlari_gosterir():
    with pytest.raises(ValueError, match="üst anahtarlar: \\['hata', 'kod'\\]") as e:
        tcmb_evds.ayristir({"kod": 1, "hata": "gizli-deger"}, ["X"])
    assert "gizli-deger" not in str(e.value)


def test_parcalar_bitisik_cakismaz_ve_1000_gozlemi_asmaz():
    bas, bit = date(2015, 1, 1), date(2026, 12, 14)
    p = tcmb_evds.parcalar(bas, bit)
    assert p[0][0] == bas and p[-1][1] == bit
    for (_, e1), (s2, _) in zip(p, p[1:], strict=False):
        assert (s2 - e1).days == 1
    for s, e in p:
        assert s <= e
        assert len(pd.bdate_range(s, e)) <= 1000


def test_parcalar_tek_gun():
    assert tcmb_evds.parcalar(date(2026, 1, 5), date(2026, 1, 5)) == [(date(2026, 1, 5),) * 2]


def test_url_ve_baslik_anahtar_ayrimi(monkeypatch):
    anahtar = "GIZLI-ANAHTAR-123"
    monkeypatch.setenv("TCMB_EVDS_API_KEY", anahtar)
    cagrilar = []

    class Yanit:
        def raise_for_status(self):
            pass

        def json(self):
            return {"items": []}

    class Oturum:
        def get(self, url, headers=None, timeout=None):
            cagrilar.append((url, headers))
            return Yanit()

    monkeypatch.setattr(tcmb_evds, "oturum", lambda **_: Oturum())
    monkeypatch.setattr(tcmb_evds, "gosterge_yaz", lambda conn, satirlar: len(list(satirlar)))
    from ml.common.durum import KaynakDurumu

    durum = KaynakDurumu()
    tcmb_evds.cek(None, date(2024, 1, 1), date(2024, 3, 1), durum)
    assert durum.durumlar["evds"] == "ok"
    assert len(cagrilar) == 2  # günlük (tek parça) + aylık
    for url, basliklar in cagrilar:
        assert anahtar not in url
        assert basliklar == {"key": anahtar}
        assert url.startswith(tcmb_evds.TABAN_URL + "series=")
    assert "frequency=5" in cagrilar[1][0]
    assert "TP.DK.USD.A.YTL-TP.DK.EUR.A.YTL" in cagrilar[0][0]
    # Günlük seriler bitişin 7 gün ötesine kadar sorgulanır (EVDS geçerlilik tarihi, -1 iş günü)
    assert "startDate=01-01-2024&endDate=08-03-2024&type=json" in cagrilar[0][0]


def test_anahtar_yoksa_atlandi(monkeypatch):
    monkeypatch.setattr(tcmb_evds, "ortam", lambda ad, zorunlu=True: None)
    from ml.common.durum import ATLANDI, KaynakDurumu

    durum = KaynakDurumu()
    assert tcmb_evds.cek(None, date(2024, 1, 1), date(2024, 2, 1), durum) == 0
    assert durum.durumlar["evds"] == ATLANDI
    assert "TCMB_EVDS_API_KEY yok" in durum.hatalar["evds"]


# ------------------------------------------------------------------ gram türetimi

BOLEN = 31.1035


def _seri(sozluk):
    return pd.Series(list(sozluk.values()), index=pd.DatetimeIndex(list(sozluk)), dtype="float64")


def test_gram_deger_ve_kaynak():
    takvim = tr_is_gunleri("2024-03-04", "2024-03-08")
    ons = _seri({"2024-03-04": 2000.0, "2024-03-05": 2010.0})
    kur = _seri({"2024-03-04": 30.0, "2024-03-05": 31.0})
    df = gram.turet(ons, kur, _seri({}), takvim, BOLEN)
    assert df.loc["2024-03-04", "deger"] == pytest.approx(2000 * 30 / BOLEN)
    assert df.loc["2024-03-05", "deger"] == pytest.approx(2010 * 31 / BOLEN)
    assert df.loc["2024-03-04", "kaynak"] == "turetilmis:ONS_USD*USDTRY/31.1035"
    assert not df["yedek"].iloc[:2].any()


def test_gram_evds_bayatsa_yedege_gecer():
    takvim = tr_is_gunleri("2024-03-04", "2024-03-15")
    ons = _seri({str(d.date()): 2000.0 for d in takvim})
    evds = _seri({"2024-03-04": 30.0})  # sonra gözlem yok → bayatlar
    yf = _seri({str(d.date()): 32.0 for d in takvim})
    df = gram.turet(ons, evds, yf, takvim, BOLEN)
    # 04 Mart gözlemi: 05,06,07 yaş 1..3 → EVDS; 08 Mart yaş 4 → yedek
    assert list(df["yedek"][:5]) == [False, False, False, False, True]
    assert df.loc["2024-03-07", "deger"] == pytest.approx(2000 * 30 / BOLEN)
    assert df.loc["2024-03-08", "kaynak"] == "turetilmis:ONS_USD*USDTRY_YF/31.1035"
    assert df.loc["2024-03-08", "deger"] == pytest.approx(2000 * 32 / BOLEN)
    assert df["yedek"].iloc[4:].all()


def test_gram_geriye_doldurma_yok():
    takvim = tr_is_gunleri("2024-03-04", "2024-03-08")
    ons = _seri({"2024-03-06": 2000.0})
    kur = _seri({"2024-03-05": 30.0})
    df = gram.turet(ons, kur, _seri({}), takvim, BOLEN)
    assert list(df.index) == list(takvim[2:])  # ilk ons 6 Mart; öncesi yok
    kur_gec = _seri({"2024-03-07": 30.0})
    df2 = gram.turet(_seri({"2024-03-04": 2000.0}), kur_gec, _seri({}), takvim, BOLEN)
    assert list(df2.index) == list(takvim[3:])  # kur 7 Mart'tan önce yok
