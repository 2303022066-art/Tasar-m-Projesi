"""Özellik ve hedef üretimi (saf fonksiyonlar + veri tabanından okuyan CLI).

Kurallar
--------
* Girdi: calendar_align.hizali_panel çıktısı. Her satır yalnızca o satırın kesmesinden
  önce erişilebilir bilgiyi içerir.
* Özellikler yalnızca geçmişe bakan işlemlerle üretilir: diff/shift(+k)/rolling.
  Negatif shift YALNIZCA hedeflerde kullanılır (`hedefler`).
* Gecikme adlandırması: `_l1` = satır t'nin kendi günlük değişimi (t-1 → t),
  `_l5` = (t-5 → t-4). Hedef t → t+h olduğundan tüm özellikler hedefe göre katı gecikmelidir.
* Ölçekleme burada YAPILMAZ; scaler'lar walk-forward penceresinde yalnızca eğitimle fit edilir
  (Faz 2, ml/models).

Kullanım: python -m ml.features.build_features [--baslangic 2015-01-01] [--kaydet]
"""

from __future__ import annotations

import argparse
import logging

import numpy as np
import pandas as pd

from ml.common.ayarlar import KOK, gostergeler, yukle
from ml.common.durum import gunluk_ayarla
from ml.common.zaman import bugun_tsi
from ml.features.calendar_align import hizali_panel, tr_is_gunleri

log = logging.getLogger("gram_altin.features")

GRAM = "XAUTRY"
# Log getirisi alınan fiyat tipi seriler
LOG_GETIRI = ["ONS_USD", "USDTRY", "EURTRY", "DXY", "SP500", "XLF", "VIX", GRAM]
# Negatif değer alabilen fiyat (WTI 20.04.2020) → basit getiri, [-1, 1] kırpılır
BASIT_GETIRI = ["PETROL_WTI"]
# Faiz/oran serileri → yüzde puan farkı
FARK = ["DGS10", "DFF", "T10YIE", "DGS2"]
# Endeks seviyeleri (pozitif) → log seviye
GPR = ["GPRD", "GPRD_THREAT", "GPRD_ACT"]
GECIKMELER = range(1, 6)


def _log_getiri(s: pd.Series) -> pd.Series:
    pozitif = s.where(s > 0)
    return np.log(pozitif / pozitif.shift(1))


def gunluk_degisimler(panel: pd.DataFrame) -> pd.DataFrame:
    """Her gösterge için t-1 → t değişimi (geçmişe bakar)."""
    d = {}
    for k in panel.columns:
        if k in LOG_GETIRI:
            d[k] = _log_getiri(panel[k])
        elif k in BASIT_GETIRI:
            d[k] = panel[k].pct_change(fill_method=None).clip(-1, 1)
        elif k in FARK:
            d[k] = panel[k].diff()
    return pd.DataFrame(d, index=panel.index)


def ozellikler(panel: pd.DataFrame) -> pd.DataFrame:
    """Model özellikleri. Satır t yalnızca panel[:t] bilgisinden hesaplanır."""
    deg = gunluk_degisimler(panel)
    f: dict[str, pd.Series] = {}

    # 1–5 günlük katı gecikmeli günlük değişimler
    for k in deg.columns:
        for j in GECIKMELER:
            f[f"{k}_d_l{j}"] = deg[k].shift(j - 1)

    # Momentum ve oynaklık (gram altın ve iki kanalı)
    for k in [GRAM, "ONS_USD", "USDTRY"]:
        if k in deg:
            f[f"{k}_mom5"] = deg[k].rolling(5, min_periods=5).sum()
            f[f"{k}_mom20"] = deg[k].rolling(20, min_periods=20).sum()
            f[f"{k}_vol20"] = deg[k].rolling(20, min_periods=20).std()

    # Seviyeler
    if "VIX" in panel:
        f["VIX_log_seviye"] = np.log(panel["VIX"].where(panel["VIX"] > 0))
    for k in FARK:
        if k in panel:
            f[f"{k}_seviye"] = panel[k]
            f[f"{k}_fark5"] = panel[k].diff(5)
    if {"DGS10", "DGS2"} <= set(panel.columns):
        f["egri_10y_2y"] = panel["DGS10"] - panel["DGS2"]
    for k in GPR:
        if k in panel:
            lg = np.log(panel[k].where(panel[k] > 0))
            f[f"{k}_log"] = lg
            f[f"{k}_log_ort5"] = lg.rolling(5, min_periods=5).mean()
    if "HABER_DUYGU" in panel:
        f["HABER_DUYGU"] = panel["HABER_DUYGU"]

    return pd.DataFrame(f, index=panel.index)


def hedefler(gram: pd.Series, ufuklar: tuple[int, ...] = (1, 5)) -> pd.DataFrame:
    """Hedef: r_h[t] = ln(G[t+h] / G[t]) ve yön (1: yukarı). GELECEĞE bakan tek yer."""
    g = gram.where(gram > 0)
    h = {}
    for u in ufuklar:
        r = np.log(g.shift(-u) / g)
        h[f"getiri_h{u}"] = r
        h[f"yon_h{u}"] = (r > 0).astype("float64").where(r.notna())
    return pd.DataFrame(h, index=gram.index)


def kanal_ayristir(panel: pd.DataFrame, pencere: int) -> pd.DataFrame:
    """Log ayrıştırma: Δln(gram) ≈ Δln(ons) + Δln(USD/TRY) (pencere = 1 veya 5 iş günü)."""
    ons = np.log(panel["ONS_USD"]).diff(pencere)
    kur = np.log(panel["USDTRY"]).diff(pencere)
    return pd.DataFrame(
        {"ons_katkisi": ons, "kur_katkisi": kur, "toplam": ons + kur}, index=panel.index
    )


def gram_turet(panel: pd.DataFrame) -> pd.Series:
    """gram ≈ (ons USD × USD/TRY) / 31,1035 (prim hariç)."""
    bolen = yukle("esikler")["tutarlilik"]["gram_ons_kur_bolen"]
    return (panel["ONS_USD"] * panel["USDTRY"] / bolen).rename(GRAM)


def eksik_gun_orani(gozlemler: dict[str, pd.Series], takvim: pd.DatetimeIndex) -> pd.Series:
    """Serinin kapsadığı aralıktaki TR iş günlerinden kaçında o tarihli gözlem YOK.

    (Doldurma öncesi ölçülür; tatil farkları ve yayın boşlukları dahil.)
    """
    oran = {}
    for kod, s in gozlemler.items():
        s = s.dropna()
        if s.empty:
            oran[kod] = float("nan")
            continue
        aralik = takvim[(takvim >= s.index.min()) & (takvim <= s.index.max())]
        var = pd.DatetimeIndex(s.index).normalize()
        oran[kod] = float((~aralik.isin(var)).mean()) if len(aralik) else float("nan")
    return pd.Series(oran, name="eksik_gun_orani").sort_index()


# --------------------------------------------------------------------------- CLI


def db_gozlemleri(baslangic: str) -> tuple[dict[str, pd.Series], pd.Series | None]:
    from ml.common.db import baglan, sorgu_df

    with baglan() as conn:
        g = sorgu_df(
            conn,
            "SELECT kod, tarih, deger FROM gosterge WHERE tarih >= %(b)s ORDER BY kod, tarih",
            params={"b": baslangic},
            tarih_sutunlari=["tarih"],
        )
        f = sorgu_df(
            conn,
            "SELECT gf.tarih, gf.kapanis FROM gunluk_fiyat gf JOIN urun u ON u.id = gf.urun_id "
            "WHERE u.kod = %(u)s AND gf.tarih >= %(b)s ORDER BY gf.tarih",
            params={"u": GRAM, "b": baslangic},
            tarih_sutunlari=["tarih"],
        )
    gozlemler = {
        k: grp.set_index("tarih")["deger"].astype("float64").rename(k)
        for k, grp in g.groupby("kod")
    }
    gram = f.set_index("tarih")["kapanis"].astype("float64").rename(GRAM) if not f.empty else None
    return gozlemler, gram


def gecikmeler() -> dict[str, int]:
    return {k: int(v.get("ek_gecikme_is_gunu") or 0) for k, v in gostergeler().items()}


def panel_kur(gozlemler: dict[str, pd.Series], takvim: pd.DatetimeIndex) -> pd.DataFrame:
    """Hizalı panel. USDTRY (EVDS) yoksa/eksikse Yahoo USDTRY_YF ile tamamlanır.

    USDTRY_YF yalnızca yedek/tutarlılık serisidir; panelde ayrı sütun olarak kalmaz.
    """
    # Yalnızca tutarlılık/yedek amaçlı seriler (model_ozelligi: false) panele girmez.
    disarida = {k for k, v in gostergeler().items() if v.get("model_ozelligi") is False}
    gozlemler = {k: v for k, v in gozlemler.items() if k not in disarida or k == "USDTRY_YF"}
    panel = hizali_panel(gozlemler, gecikmeler(), takvim)
    if "USDTRY_YF" in panel:
        yedek = panel.pop("USDTRY_YF")
        panel["USDTRY"] = panel["USDTRY"].combine_first(yedek) if "USDTRY" in panel else yedek
    return panel


def veri_seti(baslangic: str = "2015-01-01", bitis: str | None = None):
    """Veri tabanından hizalı panel, özellikler ve hedefleri üretir."""
    gozlemler, gram = db_gozlemleri(baslangic)
    # Son satır en geç TSİ'ye göre dün: bugünün kapanışı henüz kesinleşmemiştir.
    son = bitis or (pd.Timestamp(bugun_tsi()) - pd.Timedelta(days=1))
    takvim = tr_is_gunleri(baslangic, son)
    if gram is not None:
        gozlemler[GRAM] = gram
    panel = panel_kur(gozlemler, takvim)
    if GRAM not in panel:
        panel[GRAM] = gram_turet(panel)
    return gozlemler, takvim, panel, ozellikler(panel), hedefler(panel[GRAM])


def main() -> None:
    gunluk_ayarla()
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--baslangic", default="2015-01-01")
    ap.add_argument("--kaydet", action="store_true", help="ml/artifacts/ altına pickle yaz")
    a = ap.parse_args()

    gozlemler, takvim, panel, X, y = veri_seti(a.baslangic)
    print(f"İşlem günü: {len(takvim)}  ({takvim[0].date()} → {takvim[-1].date()})")
    print(f"Gösterge sayısı (ham): {len(gozlemler)}  → {sorted(gozlemler)}")
    print(f"Özellik sayısı: {X.shape[1]}")
    tam = X.join(y).dropna()
    print(f"Tüm özellik + hedef dolu satır: {len(tam)}")
    print("\nEksik gün oranı (doldurma öncesi):")
    print(eksik_gun_orani(gozlemler, takvim).to_string(float_format=lambda v: f"{v:.3%}"))
    if a.kaydet:
        hedef = KOK / "ml" / "artifacts"
        hedef.mkdir(parents=True, exist_ok=True)
        X.join(y).to_pickle(hedef / "ozellikler.pkl")
        print(f"\nKaydedildi: {hedef / 'ozellikler.pkl'}")


if __name__ == "__main__":
    main()
