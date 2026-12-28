"""Askeri saldırı sonrası yön: geçmiş saldırılarda gram altın ne yaptı, dayanağı ne?

Olay motorunun jeopolitik havuzu gerilim ENDEKSİ sıçramalarından oluşur, gerçek saldırılardan
değil. Bu modül elle derlenip doğrulanmış saldırı listesini kullanır
(config/katalog/askeri_saldirilar.csv; olaylar fiyatlara BAKILMADAN seçildi).

Ölçü: haberden önceki son kapanıştan, haberden en az 2 saat sonraki ilk kapanışa değişim (ilk gün)
ve ondan 4 işlem günü sonrasına değişim (5 gün). Olay motoru ise ilk kapanıştan SONRAKİ günü ölçer;
saldırıda asıl hareket ilk kapanışa kadar olur. Ons ve kur aynı saatte (~22.00 UTC) biten yfinance
serileridir. Yalnız olaydan önce sonuçlanmış saldırılar sayılır (sızıntı yok).
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta

import numpy as np
import pandas as pd
import psycopg
from scipy.stats import binomtest

from ml.common.ayarlar import KOK, yukle
from ml.common.db import sorgu_df
from ml.common.zaman import TSI

log = logging.getLogger("gram_altin")

TUR = "jeopolitik_eylem"
KAPANIS_UTC = pd.Timedelta(hours=22)
PAY = pd.Timedelta(hours=2)
UFUKLAR = {1: 0, 5: 4}  # ufuk → ilk kapanıştan sonraki işlem günü
_KATALOG = KOK / "config" / "katalog" / "askeri_saldirilar.csv"


def liste() -> pd.DataFrame:
    d = pd.read_csv(_KATALOG)
    d["an"] = pd.to_datetime(d["ilk_haber_utc"]).astype("datetime64[ns]")
    return d.sort_values("an", ignore_index=True)


def seriler(conn: psycopg.Connection) -> pd.DataFrame:
    """Log fiyatlar: GRAM (ons x kur), ONS, DXY; index = işlem günü."""
    d = sorgu_df(
        conn,
        "SELECT kod, tarih, deger::float8 AS deger FROM gosterge WHERE kod = ANY(%(k)s)",
        params={"k": ["ONS_USD", "DXY", "USDTRY_YF"]},
        tarih_sutunlari=["tarih"],
    )
    return seri_kur(d.pivot(index="tarih", columns="kod", values="deger"))


def seri_kur(p: pd.DataFrame) -> pd.DataFrame:
    p = p[p.index.weekday < 5].sort_index()
    p = p.assign(USDTRY_YF=p["USDTRY_YF"].ffill()).dropna()
    return pd.DataFrame(
        {
            "GRAM": np.log(p["ONS_USD"] * p["USDTRY_YF"]),
            "ONS": np.log(p["ONS_USD"]),
            "DXY": np.log(p["DXY"]),
        }
    )


def tepkiler(s: pd.DataFrame, an: datetime, olaylar: pd.DataFrame | None = None) -> pd.DataFrame:
    """`an`dan önce sonuçlanmış saldırıların 1 ve 5 günlük tepkileri (log).

    Aynı kapanışlara denk gelen saldırılar tek örnek sayılır (ilki kalır).
    """
    sinir = pd.Timestamp(an.astimezone(UTC).replace(tzinfo=None))
    kapanis = (s.index + KAPANIS_UTC).as_unit("ns")
    satirlar: dict[tuple[int, int], dict] = {}
    for o in (liste() if olaylar is None else olaylar).itertuples():
        b = kapanis.searchsorted(o.an) - 1
        i = kapanis.searchsorted(o.an + PAY)
        if b < 0 or i >= len(s) or kapanis[i] >= sinir or (b, i) in satirlar:
            continue
        r = {"tarih": o.an.tz_localize(UTC).tz_convert(TSI).date(), "baslik": o.baslik}
        r["kapsam"] = o.kapsam
        for h, ek in UFUKLAR.items():
            hazir = i + ek < len(s) and kapanis[i + ek] < sinir
            for k in s.columns:
                r[f"{k}_{h}"] = s[k].iloc[i + ek] - s[k].iloc[b] if hazir else np.nan
        satirlar[(b, i)] = r
    return pd.DataFrame(satirlar.values())


def _taban(s: pd.DataFrame, an: datetime, h: int) -> float:
    gun = pd.Timestamp(an.astimezone(UTC).replace(tzinfo=None))
    g = s["GRAM"][(s.index + KAPANIS_UTC) < gun].diff(h).dropna()
    return float((g > 0).mean())


def degerlendir(s: pd.DataFrame, an: datetime, olaylar: pd.DataFrame | None = None) -> dict | None:
    """Geçmiş saldırı istatistiği; örnek yetersizse None.

    yon: "yukari" / "asagi" yalnızca pay sıradan günden belirgin ayrılıyorsa, yoksa None.
    """
    a = yukle("son_dakika")["yon"]
    t = tepkiler(s, an, olaylar)
    if len(t) < a["min_ornek"]:
        return None

    def say(x: pd.Series) -> dict:
        x = x.dropna()
        return {"n": len(x), "k": int((x > 0).sum())}

    ilk, bes = say(t["GRAM_1"]), say(t["GRAM_5"])
    taban = _taban(s, an, 1)
    p = binomtest(ilk["k"], ilk["n"], taban).pvalue
    pay = ilk["k"] / ilk["n"]
    yon = None if p >= a["en_yuksek_p"] else ("yukari" if pay > taban else "asagi")
    return {
        "yon": yon,
        "p": p,
        "ilk": ilk,
        "taban": taban,
        "bes": bes,
        "taban_5": _taban(s, an, 5),
        "sinirli": say(t.loc[t["kapsam"] == "sinirli", "GRAM_1"]),
        "genis": say(t.loc[t["kapsam"] == "genis", "GRAM_1"]),
        "dolar_guclu": say(t.loc[t["DXY_1"] > 0, "GRAM_1"]),
        "tepkiler": t,
    }


def motor_sonucu(d: dict, en_yakin: int, min_ornek: int) -> dict:
    """openapi MotorSonucu + benzer olaylar biçimi (olay sayfası)."""
    t = d["tepkiler"]
    ufuklar = []
    for h in UFUKLAR:
        r = t[f"GRAM_{h}"].dropna()
        u = {
            "ufuk_gun": h,
            "yeterli_veri": len(r) >= min_ornek,
            "kullanilan_tur": TUR,
            "ust_tur_kullanildi": False,
            "ornek_sayisi": len(r),
        }
        if u["yeterli_veri"]:
            q10, q50, q90 = (float(x) for x in r.quantile([0.1, 0.5, 0.9]))
            u |= {"yon_orani": float((r > 0).mean()), "tipik": q50}
            u |= {"alt_sinir": q10, "ust_sinir": q90}
        ufuklar.append(u)
    benzer = [
        {
            "olay_id": None,
            "tarih": r.tarih.isoformat(),
            "baslik": r.baslik,
            "getiri_1g": float(r.GRAM_1),
            "getiri_5g": None if pd.isna(r.GRAM_5) else float(r.GRAM_5),
        }
        for r in t.iloc[::-1].head(en_yakin).itertuples()
    ]
    return {"ufuklar": ufuklar, "benzer_olaylar": benzer, "kullanilan_tur": TUR}


def saldiri_olayi_mi(tur_kod: str, kaynak: str, baslik: str) -> bool:
    """Haberden açılmış, başlığı gerçekleşmiş bir saldırıyı anlatan olay."""
    from ml.events.son_dakika import saldirilan_ulkeler

    return tur_kod == TUR and kaynak == "gdelt" and bool(saldirilan_ulkeler(baslik))


def piyasa_simdi(simdi: datetime) -> dict[str, float] | None:
    """Son kapanışa göre ons ve dolar endeksi değişimi (oran). Piyasa kapalıysa/okunamazsa None."""
    import yfinance as yf

    from ml.ingest.market import piyasa_tanimlari

    sonuc = {}
    for ad, kod in (("ons", "ONS_USD"), ("dxy", "DXY")):
        try:
            h = yf.Ticker(piyasa_tanimlari()[kod])
            dk = h.history(period="5d", interval="15m", prepost=True)["Close"].dropna()
            gun = h.history(period="10d", interval="1d", auto_adjust=False)["Close"].dropna()
        except Exception as e:  # noqa: BLE001 — canlı fiyat isteğe bağlı; bildirim yine gider
            log.warning("Son dakika: %s canlı fiyatı okunamadı (%s)", kod, type(e).__name__)
            return None
        sonuc[ad] = canli_degisim(dk, gun, simdi)
    return None if None in sonuc.values() else sonuc


def canli_degisim(dakikalik: pd.Series, gunluk: pd.Series, simdi: datetime) -> float | None:
    """Son fiyat / içinde bulunulan işlem gününden önceki kapanış - 1; veri bayatsa None."""
    if dakikalik.empty or gunluk.empty:
        return None
    son_an = dakikalik.index[-1]
    if simdi - son_an.to_pydatetime() > timedelta(minutes=90):
        return None
    # New York'ta 18.00'de yeni işlem günü başlar: o saatten sonraki fiyat ertesi güne aittir.
    islem_gunu = (son_an.tz_convert("America/New_York") + pd.Timedelta(hours=6)).date()
    onceki = [v for t, v in gunluk.items() if t.date() < islem_gunu and t.weekday() < 5]
    return float(dakikalik.iloc[-1] / onceki[-1] - 1) if onceki else None
