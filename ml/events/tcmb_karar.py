"""TCMB PPK kararının yönü: EVDS günlük serisinden (tam metin çekilmez).

TCMB "MPC Decisions" RSS başlıkları genel ("Press Release on Interest Rates (2026-53)"); yön
başlıktan çıkarılamaz. Bu modül karar gününden sonraki ilk gözlemi, karar günü ve öncesindeki son
gözlemle karşılaştırır.

SERİ SEÇİMİ (2026-12-14 gerçek EVDS çağrılarıyla doğrulandı):
- TP.BISPOLFAIZ.TUR AYLIK ve gecikmeli (son gözlem 2026-10-01); canlı karar yönü için kullanılamaz
  (config/katalog doğrulamasında geçmiş için kullanılır).
- EVDS'te günlük bir "bir hafta vadeli repo (politika) faizi" serisi bulunamadı. Günlük vekil olarak
  TP.APIFON4 (TCMB ağırlıklı ortalama fonlama maliyeti) kullanılır. SEVİYESİ politika faizi DEĞİLDİR
  (koridorun üst bandında fonlandığı dönemlerde politika faizinin üstündedir; 2026-03..07 %40,
  2026-12 %39 iken politika %37/%36), ama karar günündeki DEĞİŞİMİ izler: yeni oran karar gününü
  izleyen ilk iş gününe damgalanır (karar günü damgası eski orandır;
  ör. 2026-10-22 37,00 → 10-23 36,04).
- Fonlama rejimi (üst bant ↔ politika faizi) kararla aynı güne denk gelirse yön yanlış okunabilir;
  bu bilinen sınırlamadır. Gürültü için ESIK_PP altındaki fark "sabit" sayılır (ör. 37,09 → 37,00).
"""

from __future__ import annotations

import re
from datetime import date, datetime, timedelta

import pandas as pd

from ml.common.ayarlar import ortam
from ml.common.http import oturum
from ml.ingest.tcmb_evds import _istek, ayristir, istek_url

SERI = "TP.APIFON4"
ESIK_PP = 0.25  # puan; bunun altındaki değişim "sabit"
PENCERE_GUN = 3  # yeniden denenecek haber yaşı

ARTIRIM = "tcmb_faiz_artirimi"
INDIRIM = "tcmb_faiz_indirimi"
SABIT = "tcmb_faiz_sabit"


def politika_faizi(baslangic: date, bitis: date) -> pd.Series:
    """EVDS günlük oran serisi (index = EVDS geçerlilik tarihi, değer = yüzde)."""
    anahtar = ortam("TCMB_EVDS_API_KEY")  # yalnızca HTTP başlığında gönderilir
    govde = _istek(oturum(), istek_url([SERI], baslangic, bitis), anahtar)
    gozlem = ayristir(govde, [SERI])[SERI]
    return pd.Series(
        [v for _, v in gozlem], index=[t for t, _ in gozlem], dtype=float, name=SERI
    ).sort_index()


def karar_degisimi(seri: pd.Series, karar_tarihi: date) -> float | None:
    """Karar gününü izleyen ilk gözlem − karar günü/öncesi son gözlem; yayımlanmamışsa None."""
    if seri is None or seri.empty:
        return None
    s = seri.dropna().sort_index()
    sonra = s[[d > karar_tarihi for d in s.index]]
    once = s[[d <= karar_tarihi for d in s.index]]
    if sonra.empty or once.empty:
        return None
    return float(sonra.iloc[0] - once.iloc[-1])


def karar_yonu(seri: pd.Series, karar_tarihi: date) -> str | None:
    d = karar_degisimi(seri, karar_tarihi)
    if d is None:
        return None
    if d > ESIK_PP:
        return ARTIRIM
    if d < -ESIK_PP:
        return INDIRIM
    return SABIT


def ppk_adaylari(haberler: pd.DataFrame, simdi: datetime, gun: int = PENCERE_GUN) -> pd.DataFrame:
    """Yeniden denenecek TCMB PPK haberleri: tur_id boş ve son `gun` gün içinde (saf fonksiyon).

    Sütunlar: id, tur_id, yayin_zamani (tz-aware).
    """
    if haberler.empty:
        return haberler
    alt = simdi - timedelta(days=gun)
    m = haberler["tur_id"].isna() & (haberler["yayin_zamani"] >= alt)
    return haberler[m]


def baslik_uret(yon: str, degisim_pp: float, onceki_seviye: float | None) -> str:
    """Katalog üslubunda başlık; seviye yalnızca önceki seviye biliniyorsa yazılır."""

    def yuzde(x: float) -> str:
        return f"{x:.2f}".replace(".", ",")

    if yon == SABIT:
        s = f" %{yuzde(onceki_seviye)}" if onceki_seviye is not None else ""
        return f"TCMB politika faizini (bir hafta vadeli repo){s} düzeyinde sabit tuttu"
    bp = int(round(abs(degisim_pp) * 100 / 25.0)) * 25  # 25 bp adımına yuvarla
    fiil = "artırdı" if yon == ARTIRIM else "indirdi"
    if onceki_seviye is None:
        return f"TCMB politika faizini {bp} baz puan {fiil}"
    yeni = onceki_seviye + (bp / 100 if yon == ARTIRIM else -bp / 100)
    return (
        f"TCMB politika faizini {bp} baz puan {fiil} (bir hafta vadeli repo faizi %{yuzde(yeni)})"
    )


_SEVIYE = re.compile(r"%(\d+(?:,\d+)?)")


def seviye_cikar(baslik: str) -> float | None:
    """Katalog başlığındaki '%36,00' → 36.0."""
    m = _SEVIYE.search(baslik or "")
    return float(m[1].replace(",", ".")) if m else None
