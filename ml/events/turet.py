"""Türetilmiş olay kataloğu: GPR / TPU sıçramaları, finansal stres, ABD makro vekili.

Saf fonksiyonlar: DataFrame/Series girer, olay sözleşmesi şemasında DataFrame çıkar.
Eşikler config/esikler.yaml `katalog` bölümünden gelir (kodda sabit eşik yok).

Zaman kuralı (sızıntı koruması): her olayın "bilinme anı" (zaman_yerel + saat_dilimi) o olayı
üreten verinin tamamının kesinleştiği andır; t_b bu andan hesaplanır (event_engine.etkili_tarih).
* GPR / TPU: d günü endeksi o günün gazetelerinden hesaplanır → d günü 23:59 TSİ'de bilinir.
* Finansal stres: ABD kapanışı → d günü 16:00 America/New_York.
* ABD makro vekili: DGS2(d) ABD kapanışından sonra bilinir → 16:00 America/New_York
  (açıklama 08:30'dur ama sınıflandırma bilgisi kapanışa kadar uzanır; muhafazakâr).
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from ml.common.ayarlar import yukle

SOZLESME = [
    "tarih",
    "zaman_yerel",
    "saat_dilimi",
    "tur_kod",
    "aktor_kod",
    "baslik",
    "deger",
    "kaynak",
    "kaynak_url",
    "planli",
]

GPR_URL = "https://www.matteoiacoviello.com/gpr.htm"
TPU_URL = "https://www.matteoiacoviello.com/tpu.htm"
TPU_DOSYA_URL = "https://www.matteoiacoviello.com/tpu_files/tpu_web_latest.xlsx"
EPISOD_GUN = 5


def _bos() -> pd.DataFrame:
    return pd.DataFrame(columns=SOZLESME)


def _satirlar(
    gunler: list[pd.Timestamp],
    zaman: str,
    dilim: str,
    tur: str,
    baslik: list[str],
    deger: list[float],
    kaynak: str,
    url: str,
) -> pd.DataFrame:
    if not gunler:
        return _bos()
    return pd.DataFrame(
        {
            "tarih": [g.date().isoformat() for g in gunler],
            "zaman_yerel": zaman,
            "saat_dilimi": dilim,
            "tur_kod": tur,
            "aktor_kod": "",
            "baslik": baslik,
            "deger": deger,
            "kaynak": kaynak,
            "kaynak_url": url,
            "planli": "false",
        },
        columns=SOZLESME,
    )


# --------------------------------------------------------------------------- sıçrama


def sicrama_tablosu(seri: pd.Series, pencere: int, yuzdelik: float) -> pd.DataFrame:
    """Gün d sıçramadır: değer(d) > d'DEN ÖNCEKİ `pencere` gözlemin yüzdeliği.

    Eşik seri.shift(1) üzerinden hesaplanır → d, kendi eşiğine girmez (ileriye bakma yok).
    Pencere dolmadan (pencere gözlemden az geçmiş) eşik NaN'dır → sıçrama sayılmaz.
    """
    s = seri.dropna().astype(float).sort_index()
    esik = s.shift(1).rolling(pencere, min_periods=pencere).quantile(yuzdelik / 100.0)
    return pd.DataFrame({"deger": s, "esik": esik, "sicrama": s > esik})


def episodlari_tekillestir(gunler: list[pd.Timestamp], aralik: int = EPISOD_GUN) -> list:
    """Ardışık/yakın günleri tek episoda toplar; episodun İLK gününü döndürür.

    Bir gün, bir önceki sıçrama gününden en çok `aralik` takvim günü sonra ise aynı episoddur
    (zincirleme). Aralık aşılınca yeni episod başlar.
    """
    ilkler: list[pd.Timestamp] = []
    onceki: pd.Timestamp | None = None
    for g in sorted(gunler):
        if onceki is None or (g - onceki).days > aralik:
            ilkler.append(g)
        onceki = g
    return ilkler


def endeks_sicramalari(
    seri: pd.Series,
    tur_kod: str,
    etiket: str,
    baslik_ad: str,
    kaynak: str,
    kaynak_url: str,
    pencere: int | None = None,
    yuzdelik: float | None = None,
) -> pd.DataFrame:
    """Günlük endeks (hafta sonu dahil) için sıçrama olayları; bilinme anı d günü 23:59 TSİ."""
    k = yukle("esikler")["katalog"]
    pencere = int(pencere if pencere is not None else k["gpr_pencere_is_gunu"])
    yuzdelik = float(yuzdelik if yuzdelik is not None else k["gpr_yuzdelik"])
    tablo = sicrama_tablosu(seri, pencere, yuzdelik)
    gunler = episodlari_tekillestir(list(tablo.index[tablo["sicrama"]]))
    basliklar = [
        f"{baslik_ad} endeksinde sıçrama ({etiket} {tablo.at[g, 'deger']:.0f}, "
        f"{pencere} günlük %{yuzdelik:g} eşiği {tablo.at[g, 'esik']:.0f})"
        for g in gunler
    ]
    degerler = [float(tablo.at[g, "deger"]) for g in gunler]
    return _satirlar(
        gunler, "23:59", "Europe/Istanbul", tur_kod, basliklar, degerler, kaynak, kaynak_url
    )


def gpr_sicramalari(tehdit: pd.Series, eylem: pd.Series) -> pd.DataFrame:
    """GPRD_THREAT → jeopolitik_tehdit, GPRD_ACT → jeopolitik_eylem (ayrı ayrı)."""
    t = endeks_sicramalari(
        tehdit, "jeopolitik_tehdit", "GPR-T", "Jeopolitik tehdit", "gpr", GPR_URL
    )
    e = endeks_sicramalari(eylem, "jeopolitik_eylem", "GPR-A", "Jeopolitik eylem", "gpr", GPR_URL)
    return pd.concat([t, e], ignore_index=True)


def tpu_sicramalari(tpu: pd.Series) -> pd.DataFrame:
    """Günlük TPU (Caldara-Iacoviello) → ticaret_tarife_gerilimi; GPR ile aynı kural."""
    return endeks_sicramalari(
        tpu, "ticaret_tarife_gerilimi", "TPU", "Ticaret politikası belirsizliği", "tpu", TPU_URL
    )


# --------------------------------------------------------------------------- finansal stres


def finansal_stres(vix: pd.Series, xlf: pd.Series) -> pd.DataFrame:
    """VIX log değişimi >= eşik VEYA XLF log getirisi <= eşik (kural 'veya'), ABD işlem günü d.

    Bilinme anı: d günü 16:00 America/New_York (ABD kapanışı).
    """
    k = yukle("esikler")["katalog"]["finansal_stres"]
    if k["kural"] != "veya":
        raise ValueError(f"Desteklenmeyen finansal_stres kuralı: {k['kural']}")
    dv = np.log(vix.dropna().astype(float).sort_index()).diff()
    dx = np.log(xlf.dropna().astype(float).sort_index()).diff()
    df = pd.DataFrame({"vix": dv, "xlf": dx})
    vix_kosul = df["vix"] >= float(k["vix_log_degisim_esik"])
    xlf_kosul = df["xlf"] <= float(k["xlf_log_getiri_esik"])
    gunler = episodlari_tekillestir(list(df.index[(vix_kosul | xlf_kosul).fillna(False)]))
    basliklar, degerler = [], []
    for g in gunler:
        v, x = df.at[g, "vix"], df.at[g, "xlf"]
        parca = []
        if pd.notna(v):
            parca.append(f"VIX %{(np.exp(v) - 1) * 100:+.1f}")
        if pd.notna(x):
            parca.append(f"XLF %{(np.exp(x) - 1) * 100:+.1f}")
        basliklar.append("Finansal stres: " + ", ".join(parca))
        degerler.append(float(v) if pd.notna(v) and v >= k["vix_log_degisim_esik"] else float(x))
    return _satirlar(
        gunler, "16:00", "America/New_York", "finansal_stres", basliklar, degerler,
        "yfinance", "https://finance.yahoo.com/quote/%5EVIX/history/",
    )  # fmt: skip


# --------------------------------------------------------------------------- makro vekil

_SERI_AD = {"CPI": "TÜFE", "NFP": "Tarım dışı istihdam"}


def makro_vekil(takvim: pd.DataFrame, dgs2: pd.Series) -> pd.DataFrame:
    """ABD TÜFE / NFP açıklama günü DGS2 günlük değişiminin işareti → yön vekili.

    takvim: tarih, seri, kaynak_url (resmî BLS arşivi). DGS2(d) - DGS2(önceki gözlem).
    > 0 → abd_makro_beklenti_ustu, < 0 → abd_makro_beklenti_alti, 0 → atlanır.
    Bilinme anı d günü 16:00 America/New_York (DGS2(d) kapanışta kesinleşir).
    Kaynak 'makro_vekil': konsensüs verisi yok, gerçek sürpriz DEĞİL; ekip onayı gerekir.
    """
    s = dgs2.dropna().astype(float).sort_index()
    fark = s.diff()
    satirlar = []
    for r in takvim.itertuples(index=False):
        g = pd.Timestamp(r.tarih)
        if g not in fark.index or pd.isna(fark.at[g]):
            continue
        d = round(float(fark.at[g]), 6)
        if d == 0:
            continue
        tur = "abd_makro_beklenti_ustu" if d > 0 else "abd_makro_beklenti_alti"
        yon = "beklenti üstü" if d > 0 else "beklenti altı"
        satirlar.append(
            {
                "tarih": g.date().isoformat(),
                "zaman_yerel": "16:00",
                "saat_dilimi": "America/New_York",
                "tur_kod": tur,
                "aktor_kod": "",
                "baslik": (
                    f"ABD {_SERI_AD.get(r.seri, r.seri)} açıklama günü 2 yıllık getiri "
                    f"{d * 100:+.0f} bp (vekil: {yon})"
                ),
                "deger": d * 100,
                "kaynak": "makro_vekil",
                "kaynak_url": r.kaynak_url,
                "planli": "true",
            }
        )
    return pd.DataFrame(satirlar, columns=SOZLESME) if satirlar else _bos()
