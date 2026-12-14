"""Canlı tahmin çekirdeği (saf, veri tabanından bağımsız).

Son tam özellikli TR iş günü t için iki ufukta (1 ve 5 iş günü) yön olasılığı ve
oynaklık ölçekli getiri aralığı üretir. Eğitim satırları geri testle aynı arındırma
kuralına uyar: yalnızca hedefi t'ye kadar gerçekleşmiş satırlar kullanılır.
"""

from __future__ import annotations

import pandas as pd

from ml.features.build_features import kanal_ayristir
from ml.features.calendar_align import tr_is_gunleri
from ml.models.intervals import aralik_fit
from ml.models.train_backtest import SIGMA, VeriSeti, egitim_maskesi, model_kur

UFUKLAR = (1, 5)


def hedef_tarihi(t: pd.Timestamp, h: int) -> pd.Timestamp:
    """t'den sonraki h. TR iş günü."""
    gunler = tr_is_gunleri(t + pd.Timedelta(days=1), t + pd.Timedelta(days=30))
    return gunler[h - 1]


def baskin_kanal(ons: float, kur: float) -> str:
    if abs(ons) > 2 * abs(kur):
        return "ons"
    if abs(kur) > 2 * abs(ons):
        return "kur"
    return "karma"


def canli_tahminler(vs: VeriSeti, panel: pd.DataFrame, ayar: dict, ozet: dict) -> list[dict]:
    t = vs.X.index[-1]
    konum_t = int(vs.konum.iloc[-1])
    satir = vs.X.iloc[[-1]]
    kantiller = tuple(ayar["aralik"]["kantiller"])
    sonuc = []
    for h in UFUKLAR:
        uf = ozet["ufuklar"][str(h)]
        canli = uf["canli_model"]
        r = vs.getiri[f"getiri_h{h}"]
        egit = r.notna().to_numpy() & egitim_maskesi(vs.konum, konum_t, h)
        Xe, re = vs.X[egit], r[egit]
        model = model_kur(canli, ayar).fit(Xe, (re > 0).astype(int))
        p = float(model.predict_proba(satir)[0, 1])
        am = aralik_fit(re, Xe[SIGMA], h, kantiller)
        q = am.tahmin(satir[SIGMA], h)[0]
        k = kanal_ayristir(panel, h).loc[t]
        ons, kur = float(k["ons_katkisi"]), float(k["kur_katkisi"])
        sonuc.append(
            {
                "tarih": t.date(),
                "ufuk_gun": h,
                "hedef_tarih": hedef_tarihi(t, h).date(),
                "yon_olasiligi": min(max(p, 0.0), 1.0),
                "alt_sinir": float(q[0]),
                "tipik_getiri": float(q[1]),
                "ust_sinir": float(q[2]),
                "ornek_sayisi": None,
                "yukari_orani": None,
                "benzer_olaylar_json": None,
                "kanal_aciklama": {
                    "pencere_gun": h,
                    "ons_katkisi": ons,
                    "kur_katkisi": kur,
                    "toplam": float(k["toplam"]),
                    "baskin_kanal": baskin_kanal(ons, kur),
                },
                "model_surumu": f"{ayar['surum']}-{canli}-volq",
                "saf_modeli_gecti": bool(uf["canli_model_saf_modeli_gecti"]),
            }
        )
    return sonuc
