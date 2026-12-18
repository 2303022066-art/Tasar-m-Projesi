"""Ağsız ayrıştırma testleri: yfinance, FRED (JSON/CSV), GPR."""

from __future__ import annotations

from datetime import date

import pandas as pd

from ml.ingest import fred, gpr, market


def test_fred_json_eksik_noktayi_atlar():
    yanit = {
        "observations": [
            {"date": "2024-01-01", "value": "."},
            {"date": "2024-01-02", "value": "4.05"},
        ]
    }
    s = fred.json_satirlari("DGS10", yanit)
    assert [(x.tarih, x.deger, x.kaynak) for x in s] == [(date(2024, 1, 2), 4.05, "fred")]


def test_fred_csv_ayristirma():
    metin = "observation_date,DGS10\n2024-01-01,.\n2024-01-02,4.05\n2024-01-03,4.10\n"
    s = fred.csv_satirlari("DGS10", metin, "DGS10")
    assert [x.deger for x in s] == [4.05, 4.10]
    assert s[0].tarih == date(2024, 1, 2)


def test_gpr_cerceve_esleme_ve_hafta_sonu():
    df = pd.DataFrame(
        {
            "DAY": [20240105, 20240106, 20240107, 20230101],
            "GPRD": [100.0, 90.0, float("nan"), 50.0],
            "GPRD_THREAT": [1.0, 2.0, 3.0, 4.0],
            "GPRD_ACT": [5.0, 6.0, 7.0, 8.0],
        }
    )
    s = gpr.cerceve_satirlari(df, date(2024, 1, 1), date(2024, 12, 31))
    ana = {(x.kod, x.tarih): x.deger for x in s}
    assert ana[("GPRD", date(2024, 1, 6))] == 90.0  # cumartesi korunur
    assert ("GPRD", date(2024, 1, 7)) not in ana  # NaN atlanır
    assert ana[("GPRD_ACT", date(2024, 1, 7))] == 7.0
    assert all(x.tarih.year == 2024 for x in s)
    assert {x.kaynak for x in s} == {"gpr"}


def _yf_cerceve():
    idx = pd.DatetimeIndex(["2020-04-17", "2020-04-20", "2020-04-21"], tz="America/New_York")
    cols = pd.MultiIndex.from_product([["GC=F", "CL=F"], ["Close", "Adj Close"]])
    df = pd.DataFrame(
        {
            ("GC=F", "Close"): [1700.0, 1680.0, float("nan")],
            ("GC=F", "Adj Close"): [1700.0, 1680.0, float("nan")],
            ("CL=F", "Close"): [18.0, -37.63, 10.0],
            ("CL=F", "Adj Close"): [18.0, -37.63, 10.0],
        },
        index=idx,
    )
    return df[cols]


def test_yfinance_coklu_cerceve_ve_negatif_petrol():
    sonuc = market.cerceve_satirlari(_yf_cerceve(), {"ONS_USD": "GC=F", "PETROL_WTI": "CL=F"})
    ons = sonuc["ONS_USD"]
    assert [x.tarih for x in ons] == [date(2020, 4, 17), date(2020, 4, 20)]  # NaN düştü
    petrol = {x.tarih: x.deger for x in sonuc["PETROL_WTI"]}
    assert petrol[date(2020, 4, 20)] == -37.63
    assert all(type(x.tarih) is date for x in ons)


def test_negatif_diger_serilerde_dusurulur():
    s = pd.Series([1.0, -2.0, 0.0, 3.0], index=pd.date_range("2024-01-01", periods=4))
    assert [x.deger for x in market.kapanis_satirlari("SP500", s)] == [1.0, 3.0]


def test_ziplama_tespiti():
    s = pd.Series([10.0, 10.1, 20.0], index=pd.date_range("2024-01-01", periods=3))
    z = market.ziplamalar(market.kapanis_satirlari("USDTRY_YF", s))
    assert len(z) == 1 and z[0][0] == date(2024, 1, 3)


def test_fred_zaman_asiminda_kalan_seriler_atlanir_ve_anahtar_sizmaz(monkeypatch):
    import requests

    from ml.common.durum import ATLANDI, KaynakDurumu
    from ml.ingest import fred

    gizli = "GIZLI_FRED_ANAHTARI_123"
    cagri = []

    class SahteOturum:
        def get(self, url, params=None, timeout=None):
            cagri.append(timeout)
            raise requests.exceptions.ConnectionError(
                f"Max retries exceeded with url: /fred/series/observations?api_key={gizli}"
            )

    monkeypatch.setattr(fred, "oturum", lambda **_: SahteOturum())
    monkeypatch.setattr(fred, "ortam", lambda *a, **k: gizli)
    durum = KaynakDurumu()
    n = fred.cek(None, date(2026, 12, 1), date(2026, 12, 10), durum)

    kodlar = list(fred.fred_tanimlari())
    assert n == 0
    assert len(cagri) == 1  # ilk seri yanıt vermeyince kalanlar denenmez
    assert cagri[0] == fred.ZAMAN_ASIMI
    assert all(durum.durumlar[k] == ATLANDI for k in kodlar)
    assert not any(gizli in m for m in durum.hatalar.values())
