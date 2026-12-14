# ruff: noqa: E501
"""Geri test raporu üreticisi: backtest_ozet.json + backtest_tahminler.pkl -> markdown + PNG.

Rapordaki tüm sayılar girdilerden programatik üretilir (elle yazılmış metrik yok).
Kullanım: python -m ml.models.rapor
"""

from __future__ import annotations

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import matplotlib.ticker as mticker  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import yaml  # noqa: E402

KOK = Path(__file__).resolve().parents[2]
UYARI = "Bu içerik yatırım tavsiyesi değildir."

MODELLER = ["lojistik", "xgboost", "her_gun_yukselir", "dunku_yon_surer"]
ETIKET = {
    "lojistik": "Lojistik",
    "xgboost": "XGBoost",
    "her_gun_yukselir": "Her gün yükselir",
    "dunku_yon_surer": "Dünkü yön sürer",
}
RENK = {
    "lojistik": "#257de0",
    "xgboost": "#f47230",
    "her_gun_yukselir": "#00b894",
    "dunku_yon_surer": "#f2a600",
}
YAZI, BASLIK, IZGARA, DISARI = "#666666", "#191919", "#e6e6e6", "#ec4647"
PENCERE = 250


def f4(x: float) -> str:
    return f"{x:.4f}"


def yuzde(x: float) -> str:
    return f"%{x * 100:.1f}"


# ----------------------------------------------------------------------------- grafikler
def _stil(ax, yuzde_ekseni=True):
    ax.set_facecolor("#ffffff")
    ax.grid(axis="y", color=IZGARA, linewidth=0.6)
    ax.set_axisbelow(True)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_color("#bbbbbb")
    ax.tick_params(colors=YAZI, labelsize=9)
    if yuzde_ekseni:
        ax.yaxis.set_major_formatter(mticker.PercentFormatter(1.0, decimals=0))


def _fig(baslik):
    fig, ax = plt.subplots(figsize=(10, 4.2), dpi=150, facecolor="#ffffff")
    ax.set_title(baslik, color=BASLIK, fontsize=11, loc="left")
    return fig, ax


def _uc_etiketler(ax, uclar, aralik):
    """Çizgi uçlarına doğrudan etiket; çakışmayı dikey kaydırarak önler."""
    uclar = sorted(uclar, key=lambda t: t[1])
    min_bosluk = aralik * 0.07
    yer: list[float] = []
    for i, (_ad, y, _renk) in enumerate(uclar):
        yer.append(y if i == 0 else max(y, yer[-1] + min_bosluk))
    for (ad, _y, renk), yy in zip(uclar, yer, strict=True):
        ax.plot(
            [1.01],
            [yy],
            marker="s",
            markersize=5,
            color=renk,
            linestyle="none",
            transform=ax.get_yaxis_transform(),
            clip_on=False,
        )
        ax.annotate(
            ad,
            xy=(1.0, yy),
            xycoords=ax.get_yaxis_transform(),
            xytext=(12, 0),
            textcoords="offset points",
            va="center",
            fontsize=9,
            color=YAZI,
            annotation_clip=False,
        )


def _kaydet(fig, yol):
    fig.savefig(yol, dpi=150, facecolor="#ffffff", bbox_inches="tight")
    plt.close(fig)


def _alt(df, h):
    return df[df["h"] == h].sort_index()


def grafik_kayan_isabet(df, h, yol):
    d = _alt(df, h)
    fig, ax = _fig(f"Kayan {PENCERE} test günü yön isabeti, h={h}")
    uclar = []
    for m in MODELLER:
        s = (d[f"yon_{m}"] == d["y"]).astype(float).rolling(PENCERE).mean().dropna()
        ax.plot(s.index, s.values, color=RENK[m], linewidth=1.8, label=ETIKET[m])
        uclar.append((ETIKET[m], float(s.iloc[-1]), RENK[m]))
    ax.axhline(0.5, color="#999999", linewidth=0.8, linestyle=(0, (1, 2)))
    _stil(ax)
    ax.set_ylabel("İsabet", color=BASLIK)
    ax.legend(loc="upper left", frameon=False, fontsize=9, ncol=4, labelcolor=YAZI)
    lo, hi = ax.get_ylim()
    _uc_etiketler(ax, uclar, hi - lo)
    ax.text(d.index[PENCERE], 0.5, " Referans %50", color=YAZI, fontsize=8, va="bottom")
    _kaydet(fig, yol)


def grafik_kalibrasyon(df, h, yol):
    d = _alt(df, h)
    fig, ax = _fig(f"Kalibrasyon (güvenilirlik) diyagramı, h={h}")
    ax.plot(
        [0, 1], [0, 1], color="#999999", linewidth=1.0, linestyle="--", label="Kusursuz kalibrasyon"
    )
    kenar = np.linspace(0, 1, 11)
    tum = []
    for m in ("lojistik", "xgboost"):
        p = d[f"p_{m}"].astype(float).to_numpy()
        y = d["y"].to_numpy()
        kutu = np.clip(np.digitize(p, kenar[1:-1]), 0, 9)
        xs, ys = [], []
        for k in range(10):
            ix = kutu == k
            if ix.sum() >= 10:
                xs.append(p[ix].mean())
                ys.append(y[ix].mean())
        ax.plot(xs, ys, color=RENK[m], linewidth=1.8, marker="o", markersize=8, label=ETIKET[m])
        tum += xs + ys
    lo, hi = max(0.0, min(tum) - 0.05), min(1.0, max(tum) + 0.05)
    ax.set_xlim(lo, hi)
    ax.set_ylim(lo, hi)
    _stil(ax)
    ax.xaxis.set_major_formatter(mticker.PercentFormatter(1.0, decimals=0))
    ax.set_xlabel("Ortalama tahmin edilen yükseliş olasılığı", color=BASLIK)
    ax.set_ylabel("Gözlenen yükseliş oranı", color=BASLIK)
    ax.legend(loc="upper left", frameon=False, fontsize=9, labelcolor=YAZI)
    _kaydet(fig, yol)


def _kapsama_serisi(d):
    ic = ((d["getiri"] >= d["q10"]) & (d["getiri"] <= d["q90"])).astype(float)
    return ic


def grafik_aralik(df, yol, h=1, son=500):
    d = _alt(df, h).tail(son)
    fig, ax = _fig(f"Q10–Q90 aralığı ve gerçekleşen getiriler, h={h} (son {len(d)} test günü)")
    ax.fill_between(
        d.index, d["q10"], d["q90"], color="#cfe3f8", linewidth=0, label="Q10–Q90 aralığı"
    )
    ic = _kapsama_serisi(d).astype(bool)
    ax.scatter(d.index[ic], d["getiri"][ic], s=6, color="#8a8a8a", label="Aralık içinde", zorder=3)
    ax.scatter(d.index[~ic], d["getiri"][~ic], s=9, color=DISARI, label="Aralık dışında", zorder=4)
    _stil(ax)
    ax.yaxis.set_major_formatter(mticker.PercentFormatter(1.0, decimals=1))
    ax.set_ylabel("Getiri", color=BASLIK)
    ax.legend(loc="upper left", frameon=False, fontsize=9, ncol=3, labelcolor=YAZI)
    _kaydet(fig, yol)


def grafik_kapsama(df, h, hedef, yol):
    d = _alt(df, h)
    s = _kapsama_serisi(d).rolling(PENCERE).mean().dropna()
    fig, ax = _fig(f"Kayan {PENCERE} test günü Q10–Q90 kapsaması, h={h}")
    ax.axhspan(hedef[0], hedef[1], color="#e3e3e3", linewidth=0)
    ax.plot(s.index, s.values, color=BASLIK, linewidth=1.8)
    _stil(ax)
    ax.set_ylim(min(0.5, s.min() - 0.05), 1.0)
    ax.set_ylabel("Kapsama", color=BASLIK)
    ax.text(
        s.index[0],
        hedef[1] - 0.012,
        f"Hedef bandı %{hedef[0] * 100:.0f}–%{hedef[1] * 100:.0f}",
        color=YAZI,
        fontsize=9,
        va="top",
    )
    _kaydet(fig, yol)


# ----------------------------------------------------------------------------- markdown
def _ufuk_ozeti(u, ayar):
    h = u["h"]
    alfa = ayar["anlamlilik"]["alfa"]
    saf = u["en_iyi_saf_model"]
    mt = u["metrikler"]
    satirlar = []
    for m in ("lojistik", "xgboost"):
        p = u["anlamlilik"][m]["karar_p"]
        gecti = u["saf_modeli_gecti"][m]
        karar = (
            f"en iyi saf modeli ({ETIKET[saf]}) anlamlı biçimde geçti"
            if gecti
            else f"en iyi saf modeli ({ETIKET[saf]}) anlamlı biçimde geçemedi"
        )
        brier_k = "daha düşük" if mt[m]["brier"] < mt[saf]["brier"] else "daha yüksek veya eşit"
        satirlar.append(
            f"{ETIKET[m]} {karar} (karar p = {f4(p)}, eşik {alfa}; isabet {f4(mt[m]['isabet'])} "
            f"karşı {f4(mt[saf]['isabet'])}); Brier {f4(mt[m]['brier'])} ile saf modelin "
            f"{f4(mt[saf]['brier'])} değerinden {brier_k}."
        )
    lo, hi = u["aralik_kapsama_hedefi"]
    k = u["aralik_kapsama"]
    durum = (
        "hedef bandın içinde"
        if lo <= k <= hi
        else ("hedef bandın altında" if k < lo else "hedef bandın üzerinde")
    )
    satirlar.append(f"Q10–Q90 aralık kapsaması {yuzde(k)}; {durum} ({yuzde(lo)}–{yuzde(hi)}).")
    return f"**h={h}.** " + " ".join(satirlar)


def hipotez_kararlari(ozet):
    uf = ozet["ufuklar"].values()
    h3 = all(u["canli_model_saf_modeli_gecti"] for u in uf)
    h4 = all(
        u["aralik_kapsama_hedefi"][0] <= u["aralik_kapsama"] <= u["aralik_kapsama_hedefi"][1]
        for u in uf
    )
    return h3, h4


def _tablolar(u):
    mt = u["metrikler"]
    s = ["| Model | İsabet | MCC | Brier | n |", "|---|---:|---:|---:|---:|"]
    for m in MODELLER:
        x = mt[m]
        s.append(
            f"| {ETIKET[m]} | {f4(x['isabet'])} | {f4(x['mcc'])} | {f4(x['brier'])} | {x['n']} |"
        )
    s += [
        "",
        "Anlamlılık (McNemar tam testi, tek yönlü; b: model doğru/saf yanlış, c: model yanlış/saf doğru):",
        "",
    ]
    s += ["| Model | Alt örneklem | b | c | p |", "|---|---|---:|---:|---:|"]
    for m in ("lojistik", "xgboost"):
        a = u["anlamlilik"][m]
        if "alt_ornekler" in a:
            for ad, v in a["alt_ornekler"].items():
                s.append(
                    f"| {ETIKET[m]} | {ad} | {v['b_model_dogru_saf_yanlis']} | {v['c_model_yanlis_saf_dogru']} | {f4(v['p'])} |"
                )
            s.append(f"| {ETIKET[m]} | **karar (en büyük p)** | | | {f4(a['karar_p'])} |")
        else:
            s.append(
                f"| {ETIKET[m]} | tüm test | {a['b_model_dogru_saf_yanlis']} | {a['c_model_yanlis_saf_dogru']} | {f4(a['p'])} |"
            )
    s += [
        "",
        "Yıllık yön isabeti:",
        "",
        "| Yıl | " + " | ".join(ETIKET[m] for m in MODELLER) + " |",
        "|---|" + "---:|" * len(MODELLER),
    ]
    for yil, v in u["yillik_isabet"].items():
        s.append(f"| {yil} | " + " | ".join(f4(v[m]) for m in MODELLER) + " |")
    return "\n".join(s)


def rapor_uret(ozet: dict, tahminler: pd.DataFrame, ayar: dict, cikti_dizini) -> str:
    cikti = Path(cikti_dizini)
    img = cikti / "img"
    img.mkdir(parents=True, exist_ok=True)
    ufuklar = sorted(ozet["ufuklar"].values(), key=lambda u: u["h"])
    hedef = ayar["aralik"]["kapsama_hedefi"]
    for u in ufuklar:
        h = u["h"]
        grafik_kayan_isabet(tahminler, h, img / f"geri_test_kayan_isabet_h{h}.png")
        grafik_kalibrasyon(tahminler, h, img / f"geri_test_kalibrasyon_h{h}.png")
        grafik_kapsama(tahminler, h, hedef, img / f"geri_test_kapsama_h{h}.png")
        if h == 1:
            grafik_aralik(tahminler, img / "geri_test_aralik_h1.png", h=1)

    h3, h4 = hipotez_kararlari(ozet)
    alfa = ayar["anlamlilik"]["alfa"]
    wf, mod, v = ayar["walk_forward"], ayar["modeller"], ozet["veri"]
    L = [
        "# Geri test raporu",
        "",
        f"Model sürümü: {ozet['surum']}; rastgelelik tohumu: {ozet['tohum']}.",
        "",
    ]

    L += ["## 1. Özet", ""]
    L += [_ufuk_ozeti(u, ayar) + "\n" for u in ufuklar]
    h3s = "GEÇTİ" if h3 else "GEÇMEDİ"
    h4s = "GEÇTİ" if h4 else "GEÇMEDİ"
    L += [
        f"**H3** (canlı yön modeli, her ufukta en iyi saf modeli McNemar tek yönlü p < {alfa} ile geçer): {h3s}.",
        "",
        f"**H4** (Q10–Q90 aralık kapsaması her ufukta {yuzde(hedef[0])}–{yuzde(hedef[1])} hedef bandında kalır): {h4s}.",
        "",
    ]
    if not h3:
        L += [
            "B planı: olay motoru ve aralık tahmini öne çıkar; yön modeli uygulamada 'saf modeli geçemedi' notuyla gösterilir.",
            "",
        ]

    L += [
        "## 2. Protokol",
        "",
        f"Protokol, hiçbir model çalıştırılmadan önce `config/model.yaml` içinde ön kayıt olarak commit edilmiştir ({ayar.get('on_kayit_tarihi', 'tarih belirtilmedi')}); sonuçlar görüldükten sonra değiştirilmemiştir.",
        "",
        f"- Yürüyen ileri (walk-forward) doğrulama, genişleyen pencere; ilk eğitim {wf['ilk_egitim_is_gunu']} iş günü, her {wf['yeniden_egitim_is_gunu']} iş günde yeniden fit.",
        "- Arındırma (purge): test bloğu i'de başlıyorsa yalnızca j + h <= i olan eğitim satırları kullanılır.",
        "- Ölçekleyici pipeline içindedir; yalnızca eğitim penceresinde fit edilir.",
        "- Hiperparametreler sabit ve ön kayıtlıdır:",
        "",
        "| Model | Parametre | Değer |",
        "|---|---|---|",
    ]
    for ad, par in mod.items():
        for k, val in par.items():
            L.append(f"| {ETIKET.get(ad, ad)} | {k} | {val} |")
    L += [
        "",
        "- Saf modeller: **Her gün yükselir** (yön her zaman yukarı; olasılık eğitim penceresindeki yukarı oranı) ve **Dünkü yön sürer** (yön son 1 günlük gram getirisinin işareti; olasılık eğitimde kuralın isabet oranı). En iyi saf model, test döneminde yön isabeti en yüksek olandır.",
        f"- Anlamlılık: McNemar tam testi, tek yönlü (H1: model isabeti > saf model isabeti), alfa = {alfa}.",
        "- h=5 hedefleri örtüştüğü için test, her 5. satırdan oluşan örtüşmeyen 5 alt örneklemde yapılır; 5 p değerinin tamamı gösterilir ve karar en büyük p değerine göre verilir.",
        f"- Aralık: oynaklık ölçekli ampirik kantiller ({', '.join(str(q) for q in ayar['aralik']['kantiller'])}); kapsama hedefi {yuzde(hedef[0])}–{yuzde(hedef[1])}.",
        "- Canlı model seçimi: her ufuk için en düşük Brier skorlu model. Bu seçim geri test sonucuna dayandığından seçilen modelin raporlanan metrikleri hafif iyimserdir.",
        "",
        "Canlı model seçimleri: "
        + "; ".join(f"h={u['h']}: {ETIKET[u['canli_model']]}" for u in ufuklar)
        + ".",
        "",
        "## 3. Veri",
        "",
        f"- Satır sayısı: {v['satir']}; özellik sayısı: {v['ozellik_sayisi']}; veri aralığı: {v['ilk_tarih']} – {v['son_tarih']}.",
    ]
    for u in ufuklar:
        L.append(
            f"- h={u['h']}: test dönemi {u['test_baslangic']} – {u['test_bitis']}; {u['katman_sayisi']} katman; "
            f"test yükseliş oranı {yuzde(u['test_yukari_orani'])}."
        )
    L += ["", "## 4. Sonuçlar", ""]
    for u in ufuklar:
        L += [f"### h={u['h']}", "", _tablolar(u), ""]

    L += ["## 5. Grafikler", ""]
    for u in ufuklar:
        h = u["h"]
        L += [
            f"### h={h}",
            "",
            f"![Kayan isabet h={h}](img/geri_test_kayan_isabet_h{h}.png)",
            "",
            f"![Kalibrasyon h={h}](img/geri_test_kalibrasyon_h{h}.png)",
            "",
            f"![Kapsama h={h}](img/geri_test_kapsama_h{h}.png)",
            "",
        ]
        if h == 1:
            L += ["![Aralık h=1](img/geri_test_aralik_h1.png)", ""]

    L += [
        "## 6. Sınırlılıklar",
        "",
        "- Gram altın serisi türetilmiştir (ons × kur / 31,1035) ve yurt içi prim içermez; ons değeri ABD kapanışına (~TSİ 00.00), kur 15.30 değerine dayandığından aralarında yaklaşık 8,5 saatlik zamanlama farkı vardır. Bu bir sızıntı değildir, ancak hedefe gürültü ekler.",
        "- GPR (jeopolitik risk) serisi sonradan revize edilebilir; geçmiş değerler yayın anındaki halinden farklı olabilir.",
        "- HABER_DUYGU özelliği geçmişi olmadığı için modellerden hariç tutulmuştur.",
        "- TL değer kaybı güçlü bir yukarı eğilim yaratır; bu nedenle 'her gün yükselir' saf modeli zor bir kıyas çizgisidir.",
        "- Geri test geçmiş davranışı ölçer; gelecekteki performansı göstermez.",
        "",
        UYARI,
        "",
    ]
    md = "\n".join(L)
    (cikti / "geri_test_raporu.md").write_text(md, encoding="utf-8")
    return md


def main() -> None:
    ayar = yaml.safe_load((KOK / "config" / "model.yaml").read_text(encoding="utf-8"))
    ayar["on_kayit_tarihi"] = "2026-12-14, commit 9ffd3d4"
    ozet = json.loads((KOK / "ml" / "models" / "backtest_ozet.json").read_text(encoding="utf-8"))
    tahmin = pd.read_pickle(KOK / "ml" / "artifacts" / "backtest_tahminler.pkl")
    rapor_uret(ozet, tahmin, ayar, KOK / "docs")
    print("docs/geri_test_raporu.md yazıldı")


if __name__ == "__main__":
    main()
