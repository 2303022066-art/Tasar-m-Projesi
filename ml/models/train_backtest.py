"""Walk-forward geri test (H3, H4). Protokol: config/model.yaml (ön kayıtlı).

Sızıntı kuralları
-----------------
* Her katmanda (fold) modeller yalnızca `konum_j + h <= konum_test_baslangici` olan satırlarla
  eğitilir (arındırma/purge): eğitim hedefleri test başlamadan gerçekleşmiş olmalıdır.
* Ölçekleyici Pipeline içindedir → yalnızca o katmanın eğitim satırlarıyla fit edilir.
* Saf modellerin olasılık kalibrasyonu ve aralık kantilleri de yalnızca eğitim penceresinden.
* Hiperparametreler sabittir (ön kayıt); test sonucuna göre ayar YAPILMAZ.

Kullanım: python -m ml.models.train_backtest
  → ml/models/backtest_ozet.json (depoya girer), ml/artifacts/backtest_tahminler.pkl
"""

from __future__ import annotations

import argparse
import json
import logging
from dataclasses import dataclass

import numpy as np
import pandas as pd
from scipy.stats import binom
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import brier_score_loss, matthews_corrcoef
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from xgboost import XGBClassifier

from ml.common.ayarlar import KOK, yukle
from ml.common.durum import gunluk_ayarla
from ml.models.baselines import dunku_yon_surer, her_gun_yukselir
from ml.models.intervals import aralik_fit, kapsama

log = logging.getLogger("gram_altin.backtest")

MODELLER = ("lojistik", "xgboost")
SAFLAR = ("her_gun_yukselir", "dunku_yon_surer")
SON_GUN = "XAUTRY_d_l1"  # t-1 → t gram log getirisi (dünkü yön)
SIGMA = "XAUTRY_vol20"
OZET_YOLU = KOK / "ml" / "models" / "backtest_ozet.json"


# --------------------------------------------------------------------------- veri


@dataclass
class VeriSeti:
    X: pd.DataFrame  # özellikler (yalnızca tam dolu satırlar)
    getiri: pd.DataFrame  # getiri_h1, getiri_h5 (son satırlarda NaN)
    konum: pd.Series  # TR iş günü takvimindeki sıra numarası (arındırma için)


def model_matrisi(X: pd.DataFrame, y: pd.DataFrame, haric: list[str]) -> VeriSeti:
    konum = pd.Series(np.arange(len(X)), index=X.index)
    X = X.drop(columns=[c for c in haric if c in X.columns])
    tam = X.notna().all(axis=1)
    return VeriSeti(
        X[tam], y.loc[tam, [c for c in y.columns if c.startswith("getiri_")]], konum[tam]
    )


def veri_yukle(ayar: dict) -> VeriSeti:
    from ml.features.build_features import veri_seti

    _, _, _, X, y = veri_seti(ayar["veri"]["baslangic"])
    return model_matrisi(X, y, ayar["veri"]["haric_ozellikler"])


# --------------------------------------------------------------------------- modeller


def model_kur(ad: str, ayar: dict):
    tohum = ayar["tohum"]
    p = ayar["modeller"][ad]
    if ad == "lojistik":
        return Pipeline(
            [
                ("olcek", StandardScaler()),
                (
                    "lr",
                    LogisticRegression(
                        alpha=1.0 / p["C"], max_iter=p["max_iter"], random_state=tohum
                    ),
                ),
            ]
        )
    if ad == "xgboost":
        return XGBClassifier(
            n_estimators=p["n_estimators"],
            max_depth=p["max_depth"],
            learning_rate=p["learning_rate"],
            subsample=p["subsample"],
            colsample_bytree=p["colsample_bytree"],
            min_child_weight=p["min_child_weight"],
            reg_lambda=p["reg_lambda"],
            n_jobs=p["n_jobs"],
            tree_method=p["tree_method"],
            random_state=tohum,
            eval_metric="logloss",
        )
    raise ValueError(ad)


def egitim_maskesi(konum: pd.Series, test_baslangic_konum: int, h: int) -> np.ndarray:
    """Arındırma: hedefi test başlangıcından önce gerçekleşen satırlar (j + h <= i)."""
    return (konum.to_numpy() + h) <= test_baslangic_konum


# --------------------------------------------------------------------------- geri test


def walk_forward(vs: VeriSeti, h: int, ayar: dict, modeller=MODELLER) -> pd.DataFrame:
    """Tek ufuk için walk-forward. Dönüş: test satırı başına tahminler."""
    wf = ayar["walk_forward"]
    r = vs.getiri[f"getiri_h{h}"]
    gecerli = r.notna().to_numpy()
    X, r, konum = vs.X[gecerli], r[gecerli], vs.konum[gecerli]
    y = (r > 0).astype(int)
    n = len(X)
    ilk, adim = wf["ilk_egitim_is_gunu"], wf["yeniden_egitim_is_gunu"]
    if n <= ilk:
        raise ValueError(f"Yetersiz satır: {n} <= {ilk}")

    parcalar = []
    for katman, i in enumerate(range(ilk, n, adim)):
        test = slice(i, min(i + adim, n))
        egit = egitim_maskesi(konum, int(konum.iloc[i]), h)
        Xe, ye, re = X[egit], y[egit], r[egit]
        Xt = X.iloc[test]
        sonuc = pd.DataFrame(index=Xt.index)
        sonuc["katman"] = katman
        sonuc["egitim_n"] = int(egit.sum())
        sonuc["egitim_son"] = Xe.index.max()
        sonuc["getiri"] = r.iloc[test]
        sonuc["y"] = y.iloc[test]

        for ad in modeller:
            m = model_kur(ad, ayar).fit(Xe, ye)
            sonuc[f"p_{ad}"] = m.predict_proba(Xt)[:, 1]
        t1, p1 = her_gun_yukselir(ye, len(Xt))
        sonuc["yon_her_gun_yukselir"], sonuc["p_her_gun_yukselir"] = t1, p1
        t2, p2 = dunku_yon_surer(Xe[SON_GUN], ye, Xt[SON_GUN])
        sonuc["yon_dunku_yon_surer"], sonuc["p_dunku_yon_surer"] = t2, p2

        am = aralik_fit(re, Xe[SIGMA], h, tuple(ayar["aralik"]["kantiller"]))
        q = am.tahmin(Xt[SIGMA], h)
        sonuc["q10"], sonuc["q50"], sonuc["q90"] = q[:, 0], q[:, 1], q[:, 2]
        parcalar.append(sonuc)

    out = pd.concat(parcalar)
    for ad in modeller:
        out[f"yon_{ad}"] = (out[f"p_{ad}"] > 0.5).astype(int)
    out["konum"] = konum.loc[out.index]
    out["h"] = h
    return out


# --------------------------------------------------------------------------- metrikler


def metrikler(t: pd.DataFrame, ad: str) -> dict:
    y, yon, p = t["y"].to_numpy(), t[f"yon_{ad}"].to_numpy(), t[f"p_{ad}"].to_numpy()
    mcc = float(matthews_corrcoef(y, yon)) if len(np.unique(yon)) > 1 else 0.0
    return {
        "isabet": float(np.mean(y == yon)),
        "mcc": mcc,
        "brier": float(brier_score_loss(y, p)),
        "n": int(len(y)),
    }


def mcnemar_tek_yonlu(dogru_model: np.ndarray, dogru_saf: np.ndarray) -> dict:
    """Kesin McNemar (uyumsuz çiftlerde binom). H1: model saf modelden daha isabetli."""
    b = int(np.sum(dogru_model & ~dogru_saf))  # model doğru, saf yanlış
    c = int(np.sum(~dogru_model & dogru_saf))  # model yanlış, saf doğru
    p = float(binom.sf(b - 1, b + c, 0.5)) if b + c > 0 else 1.0
    return {"b_model_dogru_saf_yanlis": b, "c_model_yanlis_saf_dogru": c, "p": p}


def anlamlilik(t: pd.DataFrame, ad: str, saf: str, h: int) -> dict:
    dm = (t[f"yon_{ad}"] == t["y"]).to_numpy()
    ds = (t[f"yon_{saf}"] == t["y"]).to_numpy()
    if h == 1:
        return {"karar_p": mcnemar_tek_yonlu(dm, ds)["p"], **mcnemar_tek_yonlu(dm, ds)}
    # Örtüşen h-günlük hedefler: örtüşmeyen alt örneklemler (konum mod h)
    alt = {}
    for k in range(h):
        sec = (t["konum"].to_numpy() % h) == k
        alt[f"kaydirma_{k}"] = mcnemar_tek_yonlu(dm[sec], ds[sec])
    return {"karar_p": max(v["p"] for v in alt.values()), "alt_ornekler": alt}


def ozetle(t: pd.DataFrame, h: int, ayar: dict) -> dict:
    alfa = ayar["anlamlilik"]["alfa"]
    m = {ad: metrikler(t, ad) for ad in (*MODELLER, *SAFLAR)}
    en_iyi_saf = max(SAFLAR, key=lambda s: m[s]["isabet"])
    testler = {ad: anlamlilik(t, ad, en_iyi_saf, h) for ad in MODELLER}
    canli = min(MODELLER, key=lambda a: m[a]["brier"])
    gecti = {
        ad: bool(testler[ad]["karar_p"] < alfa and m[ad]["isabet"] > m[en_iyi_saf]["isabet"])
        for ad in MODELLER
    }
    yillik = (
        t.assign(yil=t.index.year)
        .groupby("yil")
        .apply(
            lambda g: pd.Series({f"{a}": float(np.mean(g[f"yon_{a}"] == g["y"])) for a in m}),
            include_groups=False,
        )
    )
    return {
        "h": h,
        "test_baslangic": str(t.index.min().date()),
        "test_bitis": str(t.index.max().date()),
        "katman_sayisi": int(t["katman"].nunique()),
        "test_yukari_orani": float(t["y"].mean()),
        "metrikler": m,
        "en_iyi_saf_model": en_iyi_saf,
        "anlamlilik": testler,
        "saf_modeli_gecti": gecti,
        "canli_model": canli,
        "canli_model_saf_modeli_gecti": gecti[canli],
        "aralik_kapsama": kapsama(t["getiri"], t["q10"], t["q90"]),
        "aralik_kapsama_hedefi": ayar["aralik"]["kapsama_hedefi"],
        "yillik_isabet": {str(k): v for k, v in yillik.round(4).to_dict("index").items()},
    }


def calistir(vs: VeriSeti, ayar: dict, ufuklar=(1, 5)) -> tuple[dict, pd.DataFrame]:
    tahminler, ozet = [], {"surum": ayar["surum"], "tohum": ayar["tohum"], "ufuklar": {}}
    for h in ufuklar:
        log.info("Walk-forward h=%d başlıyor", h)
        t = walk_forward(vs, h, ayar)
        ozet["ufuklar"][str(h)] = ozetle(t, h, ayar)
        tahminler.append(t)
    ozet["veri"] = {
        "satir": int(len(vs.X)),
        "ozellik_sayisi": int(vs.X.shape[1]),
        "ilk_tarih": str(vs.X.index.min().date()),
        "son_tarih": str(vs.X.index.max().date()),
    }
    return ozet, pd.concat(tahminler)


def main() -> None:
    gunluk_ayarla()
    argparse.ArgumentParser(description=__doc__).parse_args()
    ayar = yukle("model")
    vs = veri_yukle(ayar)
    ozet, tahminler = calistir(vs, ayar)
    OZET_YOLU.write_text(json.dumps(ozet, ensure_ascii=False, indent=2), encoding="utf-8")
    art = KOK / "ml" / "artifacts"
    art.mkdir(parents=True, exist_ok=True)
    tahminler.to_pickle(art / "backtest_tahminler.pkl")

    for h, o in ozet["ufuklar"].items():
        print(f"\n=== h={h}  test {o['test_baslangic']} → {o['test_bitis']} ===")
        print(pd.DataFrame(o["metrikler"]).T.round(4).to_string())
        print(f"En iyi saf model: {o['en_iyi_saf_model']}")
        for ad, a in o["anlamlilik"].items():
            print(f"  {ad}: McNemar tek yönlü karar p = {a['karar_p']:.4g}")
        print(f"Saf modeli geçti: {o['saf_modeli_gecti']}  | canlı model: {o['canli_model']}")
        print(f"Q10–Q90 kapsama: {o['aralik_kapsama']:.4f} (hedef {o['aralik_kapsama_hedefi']})")
    print(f"\nÖzet: {OZET_YOLU}")


if __name__ == "__main__":
    main()
