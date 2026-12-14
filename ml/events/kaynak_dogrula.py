"""Resmi kaynaklı olay kataloğu CSV'lerini doğrular (şema + çapraz kontrol).

config/katalog/ altındaki CSV'ler:
- fomc.csv, tcmb_ppk.csv, pboc_altin.csv  (olay şeması, ŞEMA)
- takvim_2027.csv                          (takvim şeması, TAKVIM_SEMA)

Kullanım:
    python -m ml.events.kaynak_dogrula               # şema + DFF + EVDS çapraz kontrolü
    python -m ml.events.kaynak_dogrula --yalniz-sema # ağ/DB gerektirmez

Çapraz kontroller:
- FOMC: DB'deki DFF (efektif fon faizi) karar günü öncesi ile karar +3 iş günü sonrası
  karşılaştırılır; yön hedef aralık değişimiyle uyuşmalıdır.
- TCMB: EVDS TP.BISPOLFAIZ.TUR (aylık politika faizi) ile CSV'den türetilen bir hafta vadeli
  repo seviyesi karşılaştırılır (ay içindeki seviye aralığına girmesi yeterlidir).
Anahtar yalnızca EVDS isteğinin `key` başlığında gider; hiçbir yere yazılmaz.
"""

from __future__ import annotations

import argparse
import re
import sys
from datetime import date, datetime
from pathlib import Path

import pandas as pd

from ml.common.ayarlar import CONFIG, yukle

KATALOG = CONFIG / "katalog"
SEMA = [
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
TAKVIM_SEMA = ["tarih", "zaman_yerel", "saat_dilimi", "tip", "baslik", "aktor_kod", "kaynak_url"]
OLAY_DOSYALARI = {
    "fomc.csv": ("fed", {"fed_faiz_indirimi", "fed_faiz_artirimi", "fed_faiz_sabit"}),
    "tcmb_ppk.csv": ("tcmb", {"tcmb_faiz_indirimi", "tcmb_faiz_artirimi", "tcmb_faiz_sabit"}),
    "pboc_altin.csv": ("pboc", {"mb_altin_alimi"}),
}
TAKVIM_DOSYASI = "takvim_2027.csv"
SAAT_DILIMLERI = {"America/New_York", "Europe/Istanbul", "Asia/Shanghai"}
TAKVIM_TIPLERI = {"toplanti", "veri_aciklamasi"}
_SAAT = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")


def tr_kucuk(metin: str) -> str:
    """Türkçe küçük harf dönüşümü (İ→i, I→ı)."""
    return metin.replace("İ", "i").replace("I", "ı").lower()


def yasak_regexleri() -> list[re.Pattern[str]]:
    return [re.compile(p, re.IGNORECASE) for p in yukle("yorum_sablonlari")["yasak_kalip_regex"]]


def yasakli_mi(baslik: str, regexler: list[re.Pattern[str]] | None = None) -> str | None:
    """Başlıkta yasaklı kalıp varsa eşleşen metni döndürür."""
    regexler = regexler if regexler is not None else yasak_regexleri()
    kucuk = tr_kucuk(baslik)
    for r in regexler:
        m = r.search(kucuk)
        if m:
            return m.group(0)
    return None


def gecerli_kodlar() -> tuple[set[str], set[str]]:
    tur = {t["kod"] for t in yukle("olay_turleri")["olay_turleri"]}
    aktor = {a["kod"] for a in yukle("aktorler")["aktorler"]}
    return tur, aktor


def oku(yol: Path) -> pd.DataFrame:
    return pd.read_csv(yol, dtype=str, keep_default_na=False, encoding="utf-8")


def _tarih_ok(s: str) -> bool:
    try:
        datetime.strptime(s, "%Y-%m-%d")
        return bool(re.fullmatch(r"\d{4}-\d{2}-\d{2}", s))
    except ValueError:
        return False


def sema_dogrula(
    df: pd.DataFrame,
    *,
    dosya: str,
    tur_kodlari: set[str],
    aktor_kodlari: set[str],
    beklenen_aktor: str | None = None,
    izinli_turler: set[str] | None = None,
) -> list[str]:
    """Olay CSV'sinin şema hatalarını döndürür (boş liste = temiz)."""
    hatalar: list[str] = []
    if list(df.columns) != SEMA:
        return [f"{dosya}: başlık hatalı: {list(df.columns)}"]
    regexler = yasak_regexleri()
    for i, r in df.iterrows():
        yer = f"{dosya} satır {i + 2} ({r['tarih']})"
        if not _tarih_ok(r["tarih"]):
            hatalar.append(f"{yer}: tarih geçersiz")
        if not _SAAT.match(r["zaman_yerel"]):
            hatalar.append(f"{yer}: zaman_yerel geçersiz '{r['zaman_yerel']}'")
        if r["saat_dilimi"] not in SAAT_DILIMLERI:
            hatalar.append(f"{yer}: saat_dilimi geçersiz '{r['saat_dilimi']}'")
        if r["tur_kod"] not in tur_kodlari:
            hatalar.append(f"{yer}: tur_kod config'te yok '{r['tur_kod']}'")
        if izinli_turler is not None and r["tur_kod"] not in izinli_turler:
            hatalar.append(f"{yer}: tur_kod bu dosyada beklenmiyor '{r['tur_kod']}'")
        if r["aktor_kod"] not in aktor_kodlari:
            hatalar.append(f"{yer}: aktor_kod config'te yok '{r['aktor_kod']}'")
        if beklenen_aktor and r["aktor_kod"] != beklenen_aktor:
            hatalar.append(f"{yer}: aktor_kod {beklenen_aktor} olmalı")
        if not r["baslik"].strip():
            hatalar.append(f"{yer}: baslik boş")
        else:
            y = yasakli_mi(r["baslik"], regexler)
            if y:
                hatalar.append(f"{yer}: baslikta yasaklı kalıp '{y}'")
        try:
            deger = float(r["deger"])
        except ValueError:
            hatalar.append(f"{yer}: deger sayısal değil '{r['deger']}'")
            deger = None
        if deger is not None:
            t = r["tur_kod"]
            if t.endswith("_indirimi") and deger >= 0:
                hatalar.append(f"{yer}: indirim için deger < 0 olmalı")
            if t.endswith("_artirimi") and deger <= 0:
                hatalar.append(f"{yer}: artırım için deger > 0 olmalı")
            if t.endswith("_sabit") and deger != 0:
                hatalar.append(f"{yer}: sabit için deger 0 olmalı")
            if t == "mb_altin_alimi" and deger <= 0:
                hatalar.append(f"{yer}: altın alımı için deger > 0 olmalı")
        if not r["kaynak"].strip():
            hatalar.append(f"{yer}: kaynak boş")
        if not r["kaynak_url"].startswith("https://"):
            hatalar.append(f"{yer}: kaynak_url https:// ile başlamalı")
        if r["planli"] not in {"true", "false"}:
            hatalar.append(f"{yer}: planli true/false olmalı '{r['planli']}'")
    for anahtar, grup in df.groupby(["tarih", "tur_kod", "aktor_kod"]):
        if len(grup) > 1:
            hatalar.append(f"{dosya}: yinelenen kayıt {anahtar}")
    return hatalar


def takvim_dogrula(
    df: pd.DataFrame, aktor_kodlari: set[str], dosya: str = TAKVIM_DOSYASI
) -> list[str]:
    hatalar: list[str] = []
    if list(df.columns) != TAKVIM_SEMA:
        return [f"{dosya}: başlık hatalı: {list(df.columns)}"]
    for i, r in df.iterrows():
        yer = f"{dosya} satır {i + 2} ({r['tarih']})"
        if not _tarih_ok(r["tarih"]):
            hatalar.append(f"{yer}: tarih geçersiz")
        elif not date(2026, 12, 15) <= date.fromisoformat(r["tarih"]) <= date(2027, 12, 31):
            hatalar.append(f"{yer}: tarih 2026-12-15..2027-12-31 dışında")
        if not _SAAT.match(r["zaman_yerel"]):
            hatalar.append(f"{yer}: zaman_yerel geçersiz")
        if r["saat_dilimi"] not in SAAT_DILIMLERI:
            hatalar.append(f"{yer}: saat_dilimi geçersiz")
        if r["tip"] not in TAKVIM_TIPLERI:
            hatalar.append(f"{yer}: tip geçersiz '{r['tip']}'")
        bos_ok = r["tip"] == "veri_aciklamasi" and r["aktor_kod"] == ""  # BLS: aktör yok
        if r["aktor_kod"] not in aktor_kodlari and not bos_ok:
            hatalar.append(f"{yer}: aktor_kod config'te yok '{r['aktor_kod']}'")
        if not r["baslik"].strip():
            hatalar.append(f"{yer}: baslik boş")
        if not r["kaynak_url"].startswith("https://"):
            hatalar.append(f"{yer}: kaynak_url https:// ile başlamalı")
    dup = df.duplicated(["tarih", "baslik", "aktor_kod"], keep=False)
    for _, r in df[dup].iterrows():
        hatalar.append(f"{dosya}: yinelenen kayıt {r['tarih']} {r['baslik']}")
    return hatalar


# ---------------------------------------------------------------- FOMC ↔ DFF
def fomc_dff_kontrol(df: pd.DataFrame, dff: pd.Series, esik_sabit: float = 0.15) -> pd.DataFrame:
    """Her FOMC kararı için DFF'nin yönünü denetler; uyuşmazlık satırlarını döndürür.

    dff: tarih indeksli (DatetimeIndex) günlük efektif fon faizi (yüzde).
    önce = karar gününden önceki son gözlem; sonra = karar + 3 iş günü.
    Beklenti: artırım/indirimde değişim yönü doğru ve |değişim| >= 0.5 * |deger|/100;
    sabitte |değişim| <= esik_sabit.
    """
    dff = dff.sort_index().dropna()
    satirlar = []
    for _, r in df.iterrows():
        t = pd.Timestamp(r["tarih"])
        onceki = dff[dff.index < t]
        sonraki = dff[dff.index <= t + pd.offsets.BDay(3)]
        if onceki.empty or sonraki.empty or sonraki.index[-1] <= t:
            satirlar.append(
                (r["tarih"], r["tur_kod"], r["deger"], None, None, None, "DFF verisi yok")
            )
            continue
        once, sonra = float(onceki.iloc[-1]), float(sonraki.iloc[-1])
        fark = sonra - once
        bp = float(r["deger"])
        if r["tur_kod"].endswith("_sabit"):
            ok = abs(fark) <= esik_sabit
        else:
            ok = fark * bp > 0 and abs(fark) >= 0.5 * abs(bp) / 100
        if not ok:
            satirlar.append((r["tarih"], r["tur_kod"], bp, once, sonra, round(fark, 3), "UYUŞMAZ"))
    return pd.DataFrame(
        satirlar, columns=["tarih", "tur_kod", "deger_bp", "dff_once", "dff_sonra", "fark", "durum"]
    )


# ---------------------------------------------------------------- TCMB ↔ EVDS
_REPO = re.compile(r"repo(?: faizi|\))\s*%(\d+,\d+)")


def repo_seviyeleri(df: pd.DataFrame) -> pd.DataFrame:
    """tcmb_ppk.csv'den (tarih, repo_seviyesi) türetir (başlıktaki repo faizi; yoksa önceki)."""
    sonuc, onceki = [], None
    for _, r in df.sort_values("tarih").iterrows():
        m = _REPO.search(r["baslik"])
        seviye = float(m.group(1).replace(",", ".")) if m else onceki
        if seviye is None:
            continue
        sonuc.append((pd.Timestamp(r["tarih"]), onceki if onceki is not None else seviye, seviye))
        onceki = seviye
    return pd.DataFrame(sonuc, columns=["tarih", "once", "sonra"])


def tcmb_evds_kontrol(df: pd.DataFrame, evds: pd.Series, tol: float = 0.01) -> pd.DataFrame:
    """Aylık EVDS politika faizi (ay sonu seviyesi), CSV'den türetilen ay sonu repo seviyesiyle
    karşılaştırılır. Koridor döneminde (repo değişmezken LON/üst bant hareket eder) repo seviyesi
    sabit kalır; politika faizi serisi de bir hafta vadeli repo olduğundan uyum beklenir.
    """
    seviyeler = repo_seviyeleri(df)
    satirlar = []
    for ay, deger in evds.dropna().items():
        ay_bas = pd.Timestamp(ay).replace(day=1)
        ay_son = ay_bas + pd.offsets.MonthEnd(0)
        onceki = seviyeler[seviyeler["tarih"] <= ay_son]
        if onceki.empty:
            continue
        beklenen = float(onceki["sonra"].iloc[-1])
        if abs(beklenen - float(deger)) > tol:
            satirlar.append((ay_bas.strftime("%Y-%m"), float(deger), beklenen))
    return pd.DataFrame(satirlar, columns=["ay", "evds", "csv_ay_sonu_repo"])


def _dff_oku() -> pd.Series:
    from ml.common.db import baglan, sorgu_df

    with baglan() as conn:
        d = sorgu_df(
            conn,
            "SELECT tarih, deger FROM gosterge WHERE kod = 'DFF' ORDER BY tarih",
            tarih_sutunlari=("tarih",),
        )
    return d.set_index("tarih")["deger"].astype(float)


def _evds_politika_faizi() -> pd.Series:
    from ml.common.ayarlar import ortam
    from ml.common.http import oturum
    from ml.ingest.tcmb_evds import AYLIK_FREKANS, ayristir, istek_url

    seri = "TP.BISPOLFAIZ.TUR"
    s = oturum()
    govde = s.get(
        istek_url([seri], date(2015, 1, 1), date.today(), AYLIK_FREKANS),
        headers={"key": ortam("TCMB_EVDS_API_KEY")},
        timeout=60,
    )
    govde.raise_for_status()
    gozlem = ayristir(govde.json(), [seri])[seri]
    return pd.Series({pd.Timestamp(t): v for t, v in gozlem})


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Olay kataloğu CSV doğrulama")
    ap.add_argument("--yalniz-sema", action="store_true", help="DB/EVDS çapraz kontrolünü atla")
    ap.add_argument("--katalog", type=Path, default=KATALOG)
    a = ap.parse_args(argv)
    tur_k, aktor_k = gecerli_kodlar()
    hata = 0
    veri: dict[str, pd.DataFrame] = {}
    for ad, (aktor, turler) in OLAY_DOSYALARI.items():
        yol = a.katalog / ad
        if not yol.exists():
            print(f"[YOK] {ad}")
            hata += 1
            continue
        df = oku(yol)
        veri[ad] = df
        h = sema_dogrula(
            df, dosya=ad, tur_kodlari=tur_k, aktor_kodlari=aktor_k,
            beklenen_aktor=aktor, izinli_turler=turler,
        )  # fmt: skip
        sayim = df["tur_kod"].value_counts().to_dict()
        print(f"[{'OK' if not h else 'HATA'}] {ad}: {len(df)} satır {sayim}")
        for x in h:
            print("   ", x)
        hata += len(h)
    yol = a.katalog / TAKVIM_DOSYASI
    if yol.exists():
        h = takvim_dogrula(oku(yol), aktor_k)
        print(f"[{'OK' if not h else 'HATA'}] {TAKVIM_DOSYASI}")
        for x in h:
            print("   ", x)
        hata += len(h)
    if a.yalniz_sema:
        return 1 if hata else 0
    if "fomc.csv" in veri:
        try:
            t = fomc_dff_kontrol(veri["fomc.csv"], _dff_oku())
            print(f"\nFOMC ↔ DFF: {len(veri['fomc.csv'])} karar, {len(t)} uyuşmazlık")
            if len(t):
                print(t.to_string(index=False))
        except Exception as e:  # DB yoksa kontrol atlanır
            print(f"\nFOMC ↔ DFF atlandı: {type(e).__name__}: {str(e)[:120]}")
    if "tcmb_ppk.csv" in veri:
        try:
            t = tcmb_evds_kontrol(veri["tcmb_ppk.csv"], _evds_politika_faizi())
            print(f"\nTCMB ↔ EVDS (TP.BISPOLFAIZ.TUR): {len(t)} uyuşmazlık")
            if len(t):
                print(t.to_string(index=False))
        except Exception as e:
            print(f"\nTCMB ↔ EVDS atlandı: {type(e).__name__}: {str(e)[:120]}")
    return 1 if hata else 0


if __name__ == "__main__":
    sys.exit(main())
