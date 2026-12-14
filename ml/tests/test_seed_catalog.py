"""Katalog türetme ve tohumlama testleri (yapay veri; ağ/DB yok, fixture'lar yalnızca burada)."""

from __future__ import annotations

from datetime import date

import numpy as np
import pandas as pd
import pytest

from ml.events import turet
from ml.events.event_engine import bugun_olay_ani, etkili_tarih
from ml.events.seed_catalog import csv_oku, dengeli_ornek, hazirla, ust_tur_tutarlilik
from ml.features.calendar_align import tr_is_gunleri

TAKVIM = tr_is_gunleri("2024-01-01", "2024-12-31")


def gunluk(degerler: list[float], bas: str = "2024-01-01") -> pd.Series:
    return pd.Series(degerler, index=pd.date_range(bas, periods=len(degerler), freq="D"))


def test_sicrama_kendi_esigine_girmez() -> None:
    taban = [1.0, 2.0, 1.0, 2.0, 1.0, 3.0, 1.5]
    t = turet.sicrama_tablosu(gunluk([*taban, 100.0]), pencere=5, yuzdelik=95)
    assert t["esik"].iloc[-1] == pytest.approx(np.quantile(taban[-5:], 0.95))
    assert bool(t["sicrama"].iloc[-1]) is True
    # d'nin değeri kendi eşiğini DEĞİŞTİRMEMELİ; ertesi günün eşiğini ise değiştirir
    t2 = turet.sicrama_tablosu(gunluk([*taban, 1000.0, 5.0]), pencere=5, yuzdelik=95)
    t1 = turet.sicrama_tablosu(gunluk([*taban, 100.0, 5.0]), pencere=5, yuzdelik=95)
    assert t1["esik"].iloc[-2] == t2["esik"].iloc[-2]
    assert t1["esik"].iloc[-1] < t2["esik"].iloc[-1]
    # Pencere dolmadan eşik yok → sıçrama yok
    assert not t["sicrama"].iloc[:5].any()


def test_episod_5_gun_tekillestirme() -> None:
    g = [pd.Timestamp(x) for x in ["2024-03-01", "2024-03-02", "2024-03-06", "2024-03-12"]]
    assert episod(g) == [pd.Timestamp("2024-03-01"), pd.Timestamp("2024-03-12")]
    # 03-06 → önceki sıçramadan (03-02) 4 gün: aynı episod; 03-12 → 6 gün: yeni episod


def episod(g: list[pd.Timestamp]) -> list[pd.Timestamp]:
    return turet.episodlari_tekillestir(g, 5)


def test_gpr_olaylari_sozlesme_ve_zaman() -> None:
    v = [1.0, 2.0] * 3 + [50.0, 60.0]
    s = gunluk(v)
    r = turet.endeks_sicramalari(
        s, "jeopolitik_tehdit", "GPR-T", "Jeopolitik tehdit", "gpr", turet.GPR_URL, 5, 95
    )
    assert list(r.columns) == turet.SOZLESME
    assert len(r) == 1  # 60 ikinci gün aynı episod
    assert r.iloc[0]["zaman_yerel"] == "23:59" and r.iloc[0]["saat_dilimi"] == "Europe/Istanbul"
    assert r.iloc[0]["aktor_kod"] == "" and r.iloc[0]["kaynak"] == "gpr"
    # Cumartesi 2024-01-06 sıçraması → t_b pazartesi 08.01
    sat = gunluk([1.0, 2.0] * 2 + [50.0], bas="2024-01-02")  # son gün 2024-01-06 (Cmt)
    r2 = turet.endeks_sicramalari(sat, "jeopolitik_eylem", "GPR-A", "x", "gpr", "u", 4, 95)
    ani = bugun_olay_ani(date.fromisoformat(r2.iloc[0]["tarih"]), "23:59", "Europe/Istanbul")
    assert r2.iloc[0]["tarih"] == "2024-01-06"
    assert etkili_tarih(ani, TAKVIM) == pd.Timestamp("2024-01-08")


def test_finansal_stres_veya_mantigi() -> None:
    idx = pd.bdate_range("2024-02-01", periods=30)
    vix = pd.Series(20.0, index=idx)
    xlf = pd.Series(40.0, index=idx)
    vix.iloc[5] = 20.0 * np.exp(0.25)  # yalnız VIX koşulu
    vix.iloc[6:] = vix.iloc[5]
    xlf.iloc[15:] = 40.0 * np.exp(-0.04)  # yalnız XLF koşulu
    xlf.iloc[20] = xlf.iloc[19] * np.exp(-0.01)  # eşik altı düşüş, olay değil
    xlf.iloc[21:] = xlf.iloc[20]
    r = turet.finansal_stres(vix, xlf)
    assert list(r["tarih"]) == [idx[5].date().isoformat(), idx[15].date().isoformat()]
    assert (r["zaman_yerel"] == "16:00").all() and (r["saat_dilimi"] == "America/New_York").all()
    assert (r["kaynak"] == "yfinance").all()
    # VE olsaydı hiçbiri çıkmazdı; ikisi de eşik altındaysa olay yok
    assert turet.finansal_stres(vix * 0 + 20, xlf * 0 + 40).empty


def test_makro_vekil_yon_ve_etkili_tarih() -> None:
    idx = pd.bdate_range("2024-05-20", periods=15)
    dgs2 = pd.Series(4.50, index=idx)
    dgs2.loc["2024-05-29":] = 4.60  # 29 Mayıs +10 bp
    dgs2.loc["2024-06-05":] = 4.50  # 5 Haziran -10 bp
    # 3 Haziran: değişim yok → atlanır
    tk = pd.DataFrame(
        {
            "tarih": ["2024-05-29", "2024-06-03", "2024-06-05", "2024-06-14"],
            "seri": ["CPI", "NFP", "CPI", "CPI"],
            "kaynak_url": "u",
        }
    )
    r = turet.makro_vekil(tk, dgs2)
    assert list(r["tur_kod"]) == ["abd_makro_beklenti_ustu", "abd_makro_beklenti_alti"]
    assert list(r["tarih"]) == ["2024-05-29", "2024-06-05"]
    assert (r["kaynak"] == "makro_vekil").all() and (r["zaman_yerel"] == "16:00").all()
    ani = bugun_olay_ani(date(2024, 5, 29), "16:00", "America/New_York")
    assert etkili_tarih(ani, TAKVIM) == pd.Timestamp("2024-05-30")  # sonraki TR iş günü
    # Cuma açıklaması → pazartesi
    cuma = bugun_olay_ani(date(2024, 6, 7), "16:00", "America/New_York")
    assert etkili_tarih(cuma, TAKVIM) == pd.Timestamp("2024-06-10")


def test_hazirla_tr_tarihi_ve_etkili_tarih() -> None:
    satir = pd.DataFrame(
        [
            {
                "tarih": "2024-05-29", "zaman_yerel": "16:00", "saat_dilimi": "America/New_York",
                "tur_kod": "abd_makro_beklenti_ustu", "aktor_kod": "", "baslik": "b", "deger": 1.0,
                "kaynak": "makro_vekil", "kaynak_url": "u", "planli": "true",
            }
        ]
    )  # fmt: skip
    df = hazirla(satir, TAKVIM, {"abd_makro_beklenti_ustu": 1}, {})
    assert df.iloc[0]["tarih"] == date(2024, 5, 29)  # 23.00 TSİ aynı gün
    assert df.iloc[0]["etkili_tarih"] == date(2024, 5, 30)
    assert df.iloc[0]["aktor_id"] is None or pd.isna(df.iloc[0]["aktor_id"])


def test_csv_sozlesme_okuyucu(tmp_path) -> None:
    iyi = tmp_path / "iyi.csv"
    iyi.write_text(
        ",".join(turet.SOZLESME) + "\n2024-01-31,14:00,America/New_York,a,b,c,0,k,u,true\n"
    )
    assert len(csv_oku(iyi)) == 1
    kotu = tmp_path / "kotu.csv"
    kotu.write_text("tarih,seri,kaynak_url\n2024-01-01,CPI,u\n")
    with pytest.raises(ValueError, match="başlık"):
        csv_oku(kotu)


def test_dengeli_ornek_kota() -> None:
    boyutlar = {"a": 50, "b": 50, "c": 50, "d": 30, "e": 3, "f": 2}
    satirlar = [
        {"id": i, "tur_kod": t, "tarih": pd.Timestamp("2024-01-01") + pd.Timedelta(days=i)}
        for t, n in boyutlar.items()
        for i in range(n)
    ]
    df = pd.DataFrame(satirlar)
    o = dengeli_ornek(df, 100, 42)
    assert len(o) == 100
    sayim = o["tur_kod"].value_counts().to_dict()
    assert sayim["e"] == 3 and sayim["f"] == 2  # küçük türler tamamen alınır
    assert 22 <= min(sayim[k] for k in "abcd") and max(sayim[k] for k in "abcd") <= 24
    pd.testing.assert_frame_equal(o, dengeli_ornek(df, 100, 42))  # deterministik


def test_ust_tur_tutarlilik_karar() -> None:
    """Karar taban orana göre fazlaya bakar (yukarı eğilim 0.5 eşiğini anlamsızlaştırır)."""
    idx = tr_is_gunleri("2024-01-01", "2024-12-31")
    n = len(idx)
    # Taban: dönüşümlü artış/azalış → taban oran ~0.5; ama her gün yükselen bir seri değil
    adim = np.where(np.arange(n) % 2 == 0, 0.01, -0.009)
    turler = {"x_a": "ust", "x_b": "ust", "y_a": "tek"}
    artis_gunleri = idx[np.arange(n) % 2 == 1][:40]  # ertesi gün +%1 → fazla > 0
    dusus_gunleri = idx[np.arange(n) % 2 == 0][1:41]  # ertesi gün −%0,9 → fazla < 0
    fiyat = pd.Series(100.0 * np.exp(np.cumsum(adim)), index=idx)

    def kat(a_gun, b_gun):
        return pd.concat(
            [
                pd.DataFrame({"tur_kod": "x_a", "etkili_tarih": a_gun[:10]}),
                pd.DataFrame({"tur_kod": "x_b", "etkili_tarih": b_gun[:10]}),
            ]
        )

    # İki alt tür de yalnızca h=1'e bakılırsa taban oranın üstünde; h=5'te ikisi de aynı
    # dönüşümlü yapıyı izler → her iki ufukta işaretler aynı → tutarlı
    t = ust_tur_tutarlilik(kat(artis_gunleri, artis_gunleri[10:]), fiyat, turler, min_olay=8)
    assert set(t["ust_tur"]) == {"ust"} and (t["karar"] == "tutarli").all()
    assert (t["fazla_h1"] > 0).all()
    # x_b düşüş öncesi günlere → h=1 fazlası zıt işaretli → tutarsız
    t2 = ust_tur_tutarlilik(kat(artis_gunleri, dusus_gunleri), fiyat, turler, min_olay=8)
    assert (t2["karar"] == "tutarsiz").all()
    # Her gün yükselen seride fazla 0'dır (taban = 1) → 0.5 kuralı "tutarlı" derdi, bu "tutarsız"
    art = pd.Series(100.0 * np.exp(0.001 * np.arange(n)), index=idx)
    t4 = ust_tur_tutarlilik(kat(artis_gunleri, dusus_gunleri), art, turler, min_olay=8)
    assert (t4["karar"] == "tutarsiz").all()
    # Yetersiz örnek (min_olay üstü) → yetersiz_veri
    t3 = ust_tur_tutarlilik(kat(artis_gunleri, dusus_gunleri), fiyat, turler, min_olay=11)
    assert (t3["karar"] == "yetersiz_veri").all()
