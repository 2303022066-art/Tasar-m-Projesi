"""Geçmiş benzer olay motoru (agent_prompt §1-B).

girdi: yeni olay e (tür k, aktör a, olay anı τ)
B ← { b ∈ katalog : tur(b) = k ve b'nin h-günlük getirisi τ anında gerçekleşmiş }
eğer |B| < min_ornek ve üst tür birleştirme açık: B ← üst türün örnekleri; kullanilan_tur = ust_tur
eğer |B| < min_ornek: "yeterli veri yok" (bildirim GÖNDERİLMEZ)
r(b) = ln(XAUTRY[t_b + h] / XAUTRY[t_b]);  yon_orani, Q50, [Q10, Q90]

Zaman kuralları (config/esikler.yaml `olay_motoru`)
---------------------------------------------------
* t_b (etkili_tarih): olayın etkilediği İLK gram kapanışı. Kapanışın kur bileşeni TSİ 15.30'da
  belirlenir; olay bu saatten ÖNCE biliniyorsa t_b = aynı TR iş günü, değilse sonraki iş günü.
  (FOMC 21.00 TSİ → ertesi iş günü; TCMB 14.00 TSİ → aynı gün.)
* Gerçekleşme payı: e anında en geç t_b(e) - 2 kapanışı kesin bilinir. Bu yüzden örnek b ancak
  konum(t_b(b)) + h <= konum(t_b(e)) - pay ise kullanılır. Basit "tarih(b) < t" yetmez:
  2 gün önceki bir olayın 5 günlük getirisi henüz gerçekleşmemiştir (sızıntı).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time

import numpy as np
import pandas as pd

from ml.common.ayarlar import yukle
from ml.common.zaman import TSI

UFUKLAR = (1, 5)


# --------------------------------------------------------------------------- zaman


def etkili_tarih(
    olay_ani: datetime, takvim: pd.DatetimeIndex, kesim: time | None = None
) -> pd.Timestamp:
    """Olay anına (saat dilimli) göre t_b: olaydan sonra oluşan ilk gram kapanışının tarihi."""
    if olay_ani.tzinfo is None:
        raise ValueError("olay_ani saat dilimi içermeli")
    if kesim is None:
        s, d = yukle("esikler")["olay_motoru"]["kesim_saati_tsi"].split(":")
        kesim = time(int(s), int(d))
    yerel = olay_ani.astimezone(TSI)
    gun = pd.Timestamp(yerel.date())
    aday = takvim[takvim >= gun]
    if len(aday) == 0:
        raise ValueError(f"Takvimde {gun.date()} sonrası iş günü yok")
    # Olay günü iş günü ve olay kesimden önce → aynı gün; aksi halde sonraki iş günü
    if aday[0] == gun and yerel.time() < kesim:
        return aday[0]
    sonraki = aday[aday > gun]
    if len(sonraki) == 0:
        raise ValueError(f"Takvimde {gun.date()} sonrası iş günü yok")
    return sonraki[0]


# --------------------------------------------------------------------------- motor


@dataclass(frozen=True)
class MotorAyar:
    min_ornek: int
    kantiller: tuple[float, float, float]
    en_yakin: int
    aktor_oncelikli: bool
    pay: int
    birlestirme: dict[str, bool]
    yon_esigi: float

    @classmethod
    def yukle(cls) -> MotorAyar:
        e = yukle("esikler")
        m = e["olay_motoru"]
        return cls(
            min_ornek=int(m["min_ornek"]),
            kantiller=tuple(m["kantiller"]),
            en_yakin=int(m["en_yakin_ornek"]),
            aktor_oncelikli=bool(m["aktor_oncelikli"]),
            pay=int(m["gerceklesme_payi_is_gunu"]),
            birlestirme=dict(e["ust_tur_birlestirme"]),
            yon_esigi=float(m["yorum_yon_esigi"]),
        )


def _getiriler(fiyat: pd.Series, t_b: pd.Series, h: int) -> pd.Series:
    """r(b) = ln(G[t_b+h] / G[t_b]); fiyat TR iş günü indeksli (eksiksiz takvim)."""
    konum = pd.Series(np.arange(len(fiyat)), index=fiyat.index)
    k0 = t_b.map(konum)
    k1 = k0 + h
    gecerli = k0.notna() & (k1 < len(fiyat))
    r = pd.Series(np.nan, index=t_b.index)
    g = fiyat.to_numpy()
    i0 = k0[gecerli].astype(int).to_numpy()
    r[gecerli] = np.log(g[i0 + h] / g[i0])
    return r


def _kanal(kanal: pd.DataFrame | None, t_b: pd.Series, h: int) -> str | None:
    """Baskın kanal: B örneklerinde ons ve kur log değişimlerinin medyan mutlak katkısı."""
    if kanal is None or t_b.empty:
        return None
    lo, lk = np.log(kanal["ONS_USD"]), np.log(kanal["USDTRY"])
    ons = (lo.shift(-h) - lo).reindex(t_b.to_numpy()).abs().median()
    kur = (lk.shift(-h) - lk).reindex(t_b.to_numpy()).abs().median()
    if not np.isfinite(ons) or not np.isfinite(kur):
        return None
    if ons > 2 * kur:
        return "ons"
    if kur > 2 * ons:
        return "kur"
    return "karma"


def motor(
    katalog: pd.DataFrame,
    fiyat: pd.Series,
    tur_kod: str,
    aktor_kod: str | None,
    etkili: pd.Timestamp,
    ayar: MotorAyar,
    turler: dict[str, str],
    kanal: pd.DataFrame | None = None,
    haric_id: int | None = None,
) -> dict:
    """Olay motoru.

    katalog: sütunlar id, tur_kod, aktor_kod, tarih, etkili_tarih, baslik
    fiyat:   XAUTRY kapanışı, TR iş günü takvimine tam hizalı (index = tarih)
    turler:  {tur_kod: ust_tur}
    etkili:  yeni olayın t_b'si (etkili_tarih ile hesaplanır)
    Dönüş, openapi MotorSonucu listesi (`ufuklar`) + benzer olaylar + yorum alanları.
    """
    konum = pd.Series(np.arange(len(fiyat)), index=fiyat.index)
    if etkili not in konum.index:
        raise ValueError(f"etkili tarih fiyat takviminde yok: {etkili}")
    k_e = int(konum[etkili])
    ust = turler[tur_kod]
    kat = katalog.copy()
    if haric_id is not None:
        kat = kat[kat["id"] != haric_id]
    kat["konum"] = kat["etkili_tarih"].map(konum)
    kat = kat[kat["konum"].notna()]

    ufuk_sonuc = []
    tum_ornek_id: set = set()
    kullanilan_genel = tur_kod
    for h in UFUKLAR:
        # Getirisi e anında gerçekleşmiş örnekler
        hazir = kat[kat["konum"] + h <= k_e - ayar.pay]
        B = hazir[hazir["tur_kod"] == tur_kod]
        kullanilan, ust_kullanildi = tur_kod, False
        if len(B) < ayar.min_ornek and ayar.birlestirme.get(ust, False):
            B = hazir[hazir["tur_kod"].map(turler) == ust]
            kullanilan, ust_kullanildi = ust, True
        r = _getiriler(fiyat, B["etkili_tarih"], h).dropna()
        n = int(len(r))
        if n < ayar.min_ornek:
            ufuk_sonuc.append(
                {
                    "ufuk_gun": h,
                    "yeterli_veri": False,
                    "kullanilan_tur": kullanilan,
                    "ust_tur_kullanildi": ust_kullanildi,
                    "ornek_sayisi": n,
                    "yon_orani": None,
                    "tipik": None,
                    "alt_sinir": None,
                    "ust_sinir": None,
                }
            )
            continue
        q10, q50, q90 = (float(np.quantile(r, q)) for q in ayar.kantiller)
        ufuk_sonuc.append(
            {
                "ufuk_gun": h,
                "yeterli_veri": True,
                "kullanilan_tur": kullanilan,
                "ust_tur_kullanildi": ust_kullanildi,
                "ornek_sayisi": n,
                "yon_orani": float(np.mean(r > 0)),
                "tipik": q50,
                "alt_sinir": q10,
                "ust_sinir": q90,
                "baskin_kanal": _kanal(kanal, B.loc[r.index, "etkili_tarih"], h),
            }
        )
        tum_ornek_id |= set(B.loc[r.index, "id"])
        if h == UFUKLAR[0]:
            kullanilan_genel = kullanilan

    # En yakın örnekler: aynı aktör önce, sonra en yeni (yalnızca kullanılan örneklerden)
    havuz = kat[kat["id"].isin(tum_ornek_id)].copy()
    if ayar.aktor_oncelikli and aktor_kod is not None:
        havuz["_aktor"] = (havuz["aktor_kod"] == aktor_kod).astype(int)
    else:
        havuz["_aktor"] = 0
    havuz = havuz.sort_values(["_aktor", "etkili_tarih"], ascending=[False, False])
    secilen = havuz.head(ayar.en_yakin)
    r1 = _getiriler(fiyat, secilen["etkili_tarih"], 1)
    r5 = _getiriler(fiyat, secilen["etkili_tarih"], 5)
    benzer = [
        {
            "olay_id": int(s.id),
            "tarih": pd.Timestamp(s.tarih).date().isoformat(),
            "baslik": s.baslik,
            "getiri_1g": None if pd.isna(r1[i]) else float(r1[i]),
            "getiri_5g": None if pd.isna(r5[i]) else float(r5[i]),
        }
        for i, s in secilen.iterrows()
    ]
    return {
        "tur_kod": tur_kod,
        "etkili_tarih": etkili.date().isoformat(),
        "kullanilan_tur": kullanilan_genel,
        "ufuklar": ufuk_sonuc,
        "benzer_olaylar": benzer,
    }


def yorum_yonu(yon_orani: float | None, esik: float) -> str:
    if yon_orani is None:
        return "belirsiz"
    if yon_orani >= esik:
        return "yukari"
    if yon_orani <= 1 - esik:
        return "asagi"
    return "belirsiz"


def bildirim_gerekli(sonuc: dict, ufuk: int = 1) -> bool:
    """Olay tetikleyicisi: |B| >= min_ornek ve yon_orani > üst veya < alt eşik."""
    b = yukle("esikler")["bildirim"]
    for u in sonuc["ufuklar"]:
        if u["ufuk_gun"] != ufuk or not u["yeterli_veri"]:
            continue
        if u["ornek_sayisi"] < b["min_ornek"]:
            return False
        return u["yon_orani"] > b["yon_orani_ust"] or u["yon_orani"] < b["yon_orani_alt"]
    return False


def bugun_olay_ani(gun: date, saat: str, saat_dilimi: str) -> datetime:
    """Yardımcı: 'HH:MM' + IANA saat dilimi → saat dilimli datetime."""
    from zoneinfo import ZoneInfo

    s, d = saat.split(":")
    return datetime.combine(gun, time(int(s), int(d)), tzinfo=ZoneInfo(saat_dilimi))
