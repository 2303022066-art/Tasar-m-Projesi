"""yfinance piyasa serileri (ONS_USD, DXY, VIX, SP500, PETROL_WTI, XLF, USDTRY_YF).

Ham (düzeltilmemiş) kapanış alınır: auto_adjust=False + "Close". XLF temettüleri günlük
yön için önemsizdir. Tarihler kaynağın kendi takvimindedir; hizalama burada yapılmaz.
"""

from __future__ import annotations

import argparse
import logging
import math
import time
from datetime import date, timedelta

import pandas as pd

from ml.common.ayarlar import gostergeler
from ml.common.db import GostergeSatiri, baglan, gosterge_yaz, son_tarih
from ml.common.durum import KaynakDurumu, gunluk_ayarla
from ml.common.zaman import bugun_tsi

log = logging.getLogger("gram_altin.market")

KAYNAK = "yfinance"
VARSAYILAN_BASLANGIC = date(2015, 1, 1)
DENEME = 4
ILK_BEKLEME = 5.0
ESIK_LOG_ZIPLAMA = 0.25
ZIPLAMA_MUAF = {"VIX", "PETROL_WTI"}
NEGATIF_IZINLI = {"PETROL_WTI"}  # WTI 2020-04-20'de negatifti


def piyasa_tanimlari() -> dict[str, str]:
    """{gosterge kodu: yfinance sembolü}."""
    return {k: g["kaynak_kodu"] for k, g in gostergeler().items() if g["kaynak"] == KAYNAK}


def kapanis_satirlari(
    kod: str, seri: pd.Series, kaynak: str = KAYNAK, negatif_izinli: bool | None = None
) -> list[GostergeSatiri]:
    """Kapanış serisi (index = zaman damgası) → GostergeSatiri listesi."""
    izin = kod in NEGATIF_IZINLI if negatif_izinli is None else negatif_izinli
    s = pd.to_numeric(seri, errors="coerce").dropna()
    if s.empty:
        return []
    idx = pd.DatetimeIndex(s.index)
    if idx.tz is not None:
        idx = idx.tz_localize(None)
    s = pd.Series(s.to_numpy(), index=idx.normalize())
    s = s[~s.index.duplicated(keep="last")].sort_index()
    if not izin:
        s = s[s > 0]
    return [GostergeSatiri(kod, t.date(), float(v), kaynak) for t, v in s.items()]


def cerceve_satirlari(
    cerceve: pd.DataFrame, semboller: dict[str, str]
) -> dict[str, list[GostergeSatiri]]:
    """yf.download çıktısı (group_by="ticker", MultiIndex sütun) → {kod: satırlar}."""
    sonuc: dict[str, list[GostergeSatiri]] = {}
    if cerceve is None or cerceve.empty:
        return sonuc
    coklu = isinstance(cerceve.columns, pd.MultiIndex)
    for kod, sembol in semboller.items():
        if coklu:
            if sembol not in cerceve.columns.get_level_values(0):
                continue
            alt = cerceve[sembol]
        else:
            alt = cerceve
        if "Close" not in alt.columns:
            continue
        satirlar = kapanis_satirlari(kod, alt["Close"])
        if satirlar:
            sonuc[kod] = satirlar
    return sonuc


def ziplamalar(satirlar: list[GostergeSatiri], esik: float = ESIK_LOG_ZIPLAMA) -> list[tuple]:
    """1 günlük |log değişim| > eşik olan (tarih, önceki, sonraki) kayıtları."""
    sonuc = []
    for a, b in zip(satirlar, satirlar[1:], strict=False):
        if a.deger > 0 and b.deger > 0 and abs(math.log(b.deger / a.deger)) > esik:
            sonuc.append((b.tarih, a.deger, b.deger))
    return sonuc


def _indir(semboller: list[str], baslangic: date, bitis: date) -> pd.DataFrame:
    import yfinance as yf

    bekleme = ILK_BEKLEME
    son_hata: Exception | None = None
    for deneme in range(1, DENEME + 1):
        try:
            df = yf.download(
                semboller if len(semboller) > 1 else semboller[0],
                start=baslangic.isoformat(),
                end=(bitis + timedelta(days=1)).isoformat(),
                auto_adjust=False,
                progress=False,
                threads=False,
                group_by="ticker",
            )
            if df is not None and not df.empty:
                return df
            son_hata = RuntimeError("boş yfinance yanıtı")
        except Exception as e:  # noqa: BLE001 — hız sınırı vb.; yeniden denenir
            son_hata = e
        log.warning("yfinance deneme %d/%d başarısız: %s", deneme, DENEME, son_hata)
        if deneme < DENEME:
            time.sleep(bekleme)
            bekleme = min(bekleme * 2, 40.0)
    raise RuntimeError(f"yfinance indirilemedi: {son_hata}")


def cek(conn, baslangic: date, bitis: date, durum: KaynakDurumu) -> int:
    tanim = piyasa_tanimlari()
    toplam = 0
    bulunan: dict[str, list[GostergeSatiri]] = {}
    try:
        bulunan = cerceve_satirlari(_indir(sorted(set(tanim.values())), baslangic, bitis), tanim)
    except Exception as e:  # noqa: BLE001
        log.warning("Toplu indirme başarısız, sembol sembol denenecek: %s", e)
    for kod, sembol in tanim.items():
        if kod in bulunan:
            continue
        with durum.kaynak(kod):
            df = _indir([sembol], baslangic, bitis)
            tek = cerceve_satirlari(df, {kod: sembol})
            if kod not in tek:
                tek = cerceve_satirlari(
                    pd.concat({sembol: df}, axis=1)
                    if not isinstance(df.columns, pd.MultiIndex)
                    else df,
                    {kod: sembol},
                )
            if kod not in tek:
                raise RuntimeError(f"{sembol} için veri yok")
            bulunan[kod] = tek[kod]
    # Kesinleşmemiş (bugünkü, gün içi) barlar atılır; ertesi gün artımlı çekim kesin değeri yazar.
    # Hafta sonu tarihli bar, pazar akşamı açılan pazartesi seansının yarım kaydıdır.
    bugun = bugun_tsi()
    bulunan = {
        k: [s for s in v if s.tarih < bugun and s.tarih.weekday() < 5] for k, v in bulunan.items()
    }
    for kod, satirlar in bulunan.items():
        with durum.kaynak(kod):
            if kod not in ZIPLAMA_MUAF:
                for t, a, b in ziplamalar(satirlar):
                    log.warning("Büyük sıçrama %s %s: %.4f -> %.4f", kod, t, a, b)
            toplam += gosterge_yaz(conn, satirlar)
            log.info("%s: %d satır işlendi", kod, len(satirlar))
    return toplam


def varsayilan_baslangic(conn, kodlar=None) -> date:
    kodlar = kodlar if kodlar is not None else piyasa_tanimlari()
    sonlar = [son_tarih(conn, k) for k in kodlar]
    if not sonlar or any(s is None for s in sonlar):
        return VARSAYILAN_BASLANGIC
    return min(sonlar) - timedelta(days=10)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--baslangic", type=date.fromisoformat)
    p.add_argument("--bitis", type=date.fromisoformat, default=date.today())
    a = p.parse_args()
    gunluk_ayarla()
    durum = KaynakDurumu()
    with baglan() as conn:
        bas = a.baslangic or varsayilan_baslangic(conn, piyasa_tanimlari())
        n = cek(conn, bas, a.bitis, durum)
        conn.commit()
    log.info("Yazılan/değişen satır: %d (%s - %s)", n, bas, a.bitis)
    print(durum.ozet())
    raise SystemExit(1 if durum.hepsi_basarisiz else 0)


if __name__ == "__main__":
    main()
