"""Geçmiş olay kataloğunu üretir ve `olay` / `takvim` tablolarına idempotent yazar.

Kullanım:  python -m ml.events.seed_catalog [--kuru] [--docs-yok]

Kaynaklar
* ml.events.turet: GPR / TPU sıçramaları, finansal stres, ABD makro vekili (veritabanındaki
  göstergelerden + config/katalog/abd_makro_takvim.csv + TPU xlsx indirmesi)
* config/katalog/*.csv: olay sözleşmesi başlığına uyan resmî CSV'ler (fomc, tcmb_ppk, pboc_altin)
* config/katalog/takvim_2027.csv → `takvim` tablosu

Zaman: olay_ani = bugun_olay_ani(tarih, zaman_yerel, saat_dilimi); DB `tarih` = olay anının
TSİ tarihi; etkili_tarih (t_b) = event_engine.etkili_tarih(olay_ani, TR iş günü takvimi).
Upsert (tur_id, aktor_id, tarih) üzerinde; etki_yorumu / motor_sonucu / onemli ELLENMEZ.
"""

from __future__ import annotations

import argparse
import io
import sys
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import psycopg

from ml.common.ayarlar import CONFIG, KOK, yukle
from ml.common.db import baglan, sorgu_df
from ml.common.zaman import TSI
from ml.events import turet
from ml.events.event_engine import _getiriler, bugun_olay_ani, etkili_tarih
from ml.events.turet import SOZLESME
from ml.features.calendar_align import tr_is_gunleri

KATALOG_DIZIN = CONFIG / "katalog"
DOCS = KOK / "docs"
YOK_SAYILAN = {"abd_makro_takvim.csv", "takvim_2027.csv", "askeri_saldirilar.csv"}
MIN_OLAY = 8


def log(*a: object) -> None:
    print(*a, file=sys.stderr, flush=True)


# --------------------------------------------------------------------------- CSV sözleşmesi


def csv_oku(yol: Path | str) -> pd.DataFrame:
    """Olay sözleşmesi CSV'sini okur; başlık sözleşmeyle birebir değilse ValueError."""
    df = pd.read_csv(yol, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    if sorted(df.columns) != sorted(SOZLESME):
        raise ValueError(
            f"{Path(yol).name}: başlık sözleşmeye uymuyor. Beklenen {SOZLESME}, bulunan "
            f"{list(df.columns)}"
        )
    df = df[SOZLESME].copy()
    df["deger"] = pd.to_numeric(df["deger"].replace("", np.nan), errors="coerce")
    return df


def resmi_csvler() -> pd.DataFrame:
    parcalar = []
    for yol in sorted(KATALOG_DIZIN.glob("*.csv")):
        if yol.name in YOK_SAYILAN:
            continue
        try:
            df = csv_oku(yol)
        except ValueError as e:
            log(f"ATLANDI (şema): {e}")
            continue
        log(f"CSV: {yol.name} {len(df)} satır")
        parcalar.append(df)
    if not parcalar:
        return pd.DataFrame(columns=SOZLESME)
    return pd.concat(parcalar, ignore_index=True)


# --------------------------------------------------------------------------- türetme girdileri


def _gosterge(conn: psycopg.Connection, kod: str) -> pd.Series:
    df = sorgu_df(
        conn, "SELECT tarih, deger FROM gosterge WHERE kod = %(k)s ORDER BY tarih",
        {"k": kod}, tarih_sutunlari=("tarih",),
    )  # fmt: skip
    return pd.Series(
        df["deger"].to_numpy(dtype=float), index=pd.DatetimeIndex(df["tarih"]), name=kod
    )


def tpu_gunluk_indir() -> pd.Series | None:
    """Caldara-Iacoviello günlük TPU (TPU_DAILY sayfası, TPUD_index). Hata → None (atlanır)."""
    from ml.common.http import oturum

    try:
        r = oturum(deneme=3).get(turet.TPU_DOSYA_URL, timeout=90)
        r.raise_for_status()
        df = pd.read_excel(io.BytesIO(r.content), sheet_name="TPU_DAILY")
    except Exception as e:  # ağ/format hatası katalog üretimini durdurmasın
        log(f"TPU indirilemedi, atlandı: {type(e).__name__}")
        return None
    return pd.Series(
        df["TPUD_index"].to_numpy(dtype=float), index=pd.DatetimeIndex(df["DATE"]), name="TPU"
    )


def turetilmis_satirlar(conn: psycopg.Connection) -> pd.DataFrame:
    parcalar = [
        turet.gpr_sicramalari(_gosterge(conn, "GPRD_THREAT"), _gosterge(conn, "GPRD_ACT")),
        turet.finansal_stres(_gosterge(conn, "VIX"), _gosterge(conn, "XLF")),
    ]
    tpu = tpu_gunluk_indir()
    if tpu is not None:
        parcalar.append(turet.tpu_sicramalari(tpu))
    yol = KATALOG_DIZIN / "abd_makro_takvim.csv"
    if yol.exists():
        tk = pd.read_csv(yol, dtype=str)
        parcalar.append(turet.makro_vekil(tk, _gosterge(conn, "DGS2")))
    else:
        log("abd_makro_takvim.csv yok, makro vekil atlandı")
    return pd.concat([p for p in parcalar if len(p)], ignore_index=True)


# --------------------------------------------------------------------------- hazırlık


def hazirla(
    satirlar: pd.DataFrame,
    takvim: pd.DatetimeIndex,
    tur_id: dict[str, int],
    aktor_id: dict[str, int],
) -> pd.DataFrame:
    """Sözleşme satırları → DB satırları (tur_id, aktor_id, tarih, olay_zamani, etkili_tarih...)."""
    kayit, atlanan = [], 0
    for r in satirlar.itertuples(index=False):
        if r.tur_kod not in tur_id or (r.aktor_kod and r.aktor_kod not in aktor_id):
            atlanan += 1
            log(f"ATLANDI (bilinmeyen kod): {r.tarih} {r.tur_kod} {r.aktor_kod}")
            continue
        ani = bugun_olay_ani(date.fromisoformat(r.tarih), r.zaman_yerel, r.saat_dilimi)
        kayit.append(
            {
                "tur_kod": r.tur_kod,
                "tur_id": tur_id[r.tur_kod],
                "aktor_id": aktor_id[r.aktor_kod] if r.aktor_kod else None,
                "tarih": ani.astimezone(TSI).date(),
                "olay_zamani": ani,
                "etkili_tarih": etkili_tarih(ani, takvim).date(),
                "baslik": r.baslik,
                "kaynak": r.kaynak,
                "kaynak_url": r.kaynak_url or None,
            }
        )
    df = pd.DataFrame(kayit)
    if df.empty:
        return df
    kopya = df.duplicated(["tur_id", "aktor_id", "tarih"], keep="first")
    if kopya.any():
        log(f"{int(kopya.sum())} satır aynı (tür, aktör, gün) → ilki tutuldu")
    return df[~kopya].reset_index(drop=True)


_OLAY_SQL = """
INSERT INTO olay (tur_id, aktor_id, tarih, olay_zamani, etkili_tarih, baslik, onay_durumu,
                  kaynak, kaynak_url)
VALUES (%(tur_id)s, %(aktor_id)s, %(tarih)s, %(olay_zamani)s, %(etkili_tarih)s, %(baslik)s,
        'otomatik', %(kaynak)s, %(kaynak_url)s)
ON CONFLICT ON CONSTRAINT uq_olay_gun_aktor_tur DO UPDATE
SET baslik = EXCLUDED.baslik, kaynak = EXCLUDED.kaynak, kaynak_url = EXCLUDED.kaynak_url,
    olay_zamani = EXCLUDED.olay_zamani, etkili_tarih = EXCLUDED.etkili_tarih,
    guncelleme_t = now()
WHERE (olay.baslik, olay.kaynak, olay.kaynak_url, olay.olay_zamani, olay.etkili_tarih)
      IS DISTINCT FROM
      (EXCLUDED.baslik, EXCLUDED.kaynak, EXCLUDED.kaynak_url, EXCLUDED.olay_zamani,
       EXCLUDED.etkili_tarih)
RETURNING (xmax = 0) AS eklendi
"""


def olay_yaz(conn: psycopg.Connection, df: pd.DataFrame) -> pd.DataFrame:
    """Upsert; tür başına eklenen / güncellenen / değişmeyen sayısı."""
    sayac: dict[str, dict[str, int]] = {}
    with conn.cursor() as cur:
        for r in df.to_dict("records"):
            r["aktor_id"] = None if pd.isna(r["aktor_id"]) else int(r["aktor_id"])
            r["tur_id"] = int(r["tur_id"])
            cur.execute(_OLAY_SQL, r)
            s = sayac.setdefault(r["tur_kod"], {"eklendi": 0, "guncellendi": 0, "ayni": 0})
            row = cur.fetchone()
            s["ayni" if row is None else ("eklendi" if row[0] else "guncellendi")] += 1
    return pd.DataFrame(sayac).T.fillna(0).astype(int).sort_index()


def takvim_yaz(conn: psycopg.Connection, aktor_id: dict[str, int]) -> int:
    """config/katalog/takvim_2027.csv → takvim (UNIQUE (tarih, baslik))."""
    yol = KATALOG_DIZIN / "takvim_2027.csv"
    if not yol.exists():
        log("takvim_2027.csv yok, takvim atlandı")
        return 0
    df = pd.read_csv(yol, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    eksik = {"tarih", "tip", "baslik"} - set(df.columns)
    if eksik:
        raise ValueError(f"takvim_2027.csv zorunlu sütunlar eksik: {sorted(eksik)}")
    sql = """
    INSERT INTO takvim (tarih, zaman, tip, baslik, aktor_id, kaynak_url)
    VALUES (%s, %s, %s, %s, %s, %s)
    ON CONFLICT ON CONSTRAINT uq_takvim DO UPDATE
    SET zaman = EXCLUDED.zaman, tip = EXCLUDED.tip, aktor_id = EXCLUDED.aktor_id,
        kaynak_url = EXCLUDED.kaynak_url, guncelleme_t = now()
    """
    n = 0
    with conn.cursor() as cur:
        for r in df.to_dict("records"):
            zaman = None
            if r.get("zaman_yerel") and r.get("saat_dilimi"):
                zaman = bugun_olay_ani(
                    date.fromisoformat(r["tarih"]), r["zaman_yerel"], r["saat_dilimi"]
                )
            ak = aktor_id.get(r.get("aktor_kod", ""))
            cur.execute(
                sql,
                (r["tarih"], zaman, r["tip"], r["baslik"], ak, r.get("kaynak_url") or None),
            )
            n += 1
    return n


# --------------------------------------------------------------------------- analiz / örnekleme


def ust_tur_tutarlilik(
    katalog: pd.DataFrame,
    fiyat: pd.Series,
    turler: dict[str, str] | None = None,
    min_olay: int = MIN_OLAY,
    ufuklar: tuple[int, ...] = (1, 5),
) -> pd.DataFrame:
    """Üst tür birleştirme tutarlılığı.

    katalog: tur_kod, etkili_tarih. fiyat: XAUTRY kapanış (index = tarih).
    r = ln(G[t_b+h] / G[t_b]). ≥2 alt türü olan her üst tür için, ≥min_olay olaylı her alt tür:
    yon_orani (r>0 payı) ve medyan r (h=1, h=5).

    Gram altında güçlü yukarı eğilim olduğundan (TL değer kaybı) 0.5 eşiği anlamsızdır: neredeyse
    her tür 0.5'in üstünde kalır. Bu yüzden karşılaştırma TABAN ORANA göre yapılır:
    taban_h = tüm iş günlerinde r_h > 0 payı; fazla_h = yon_orani - taban_h.
    Tutarlı = nitelikli alt türlerin hepsinde fazla_h her iki ufukta aynı işarette (0 → tutarsız).
    """
    taban = {}
    g = fiyat.dropna()
    for h in ufuklar:
        rt = np.log(g.shift(-h) / g).dropna()
        taban[h] = float((rt > 0).mean()) if len(rt) else np.nan
    if turler is None:
        turler = {t["kod"]: t["ust_tur"] for t in yukle("olay_turleri")["olay_turleri"]}
    ust_alt: dict[str, list[str]] = {}
    for kod, ust in turler.items():
        ust_alt.setdefault(ust, []).append(kod)
    satirlar = []
    for ust, altlar in sorted(ust_alt.items()):
        if len(altlar) < 2:
            continue
        nitelikli = []
        for kod in sorted(altlar):
            tb = katalog.loc[katalog["tur_kod"] == kod, "etkili_tarih"].reset_index(drop=True)
            s = {"ust_tur": ust, "tur_kod": kod, "n": len(tb)}
            for h in ufuklar:
                r = _getiriler(fiyat, pd.Series(pd.to_datetime(tb)), h).dropna()
                s[f"n_h{h}"] = len(r)
                s[f"yon_h{h}"] = float((r > 0).mean()) if len(r) else np.nan
                s[f"taban_h{h}"] = taban[h]
                s[f"fazla_h{h}"] = s[f"yon_h{h}"] - taban[h]
                s[f"medyan_h{h}"] = float(r.median()) if len(r) else np.nan
            s["nitelikli"] = len(tb) >= min_olay
            if s["nitelikli"]:
                nitelikli.append(s)
            satirlar.append(s)
        taraf_uyumu = len(nitelikli) >= 2
        if taraf_uyumu:
            for h in ufuklar:
                isaret = {np.sign(s[f"fazla_h{h}"]) for s in nitelikli}
                taraf_uyumu &= len(isaret) == 1 and 0 not in isaret
        karar = (
            "yetersiz_veri" if len(nitelikli) < 2 else ("tutarli" if taraf_uyumu else "tutarsiz")
        )
        for s in satirlar:
            if s["ust_tur"] == ust:
                s["karar"] = karar
    cikti = [
        "ust_tur",
        "tur_kod",
        "n",
        "yon_h1",
        "fazla_h1",
        "medyan_h1",
        "yon_h5",
        "fazla_h5",
        "medyan_h5",
        "karar",
    ]
    return (
        pd.DataFrame(satirlar, columns=[*cikti, "nitelikli"])[cikti]
        if satirlar
        else (pd.DataFrame(columns=cikti))
    )


def dengeli_ornek(df: pd.DataFrame, n: int = 100, seed: int = 42) -> pd.DataFrame:
    """Türler arasında eşit kotalı örnek; küçük türlerin kullanılmayan kotası dağıtılır."""
    boy = df.groupby("tur_kod").size().sort_index()
    kota = dict.fromkeys(boy.index, 0)
    kalan = min(n, int(boy.sum()))
    aktif = [t for t in boy.index if boy[t] > 0]
    while kalan > 0 and aktif:
        pay, art = divmod(kalan, len(aktif))
        if pay == 0:
            for t in aktif[:art]:
                kota[t] += 1
            break
        for t in aktif:
            ekle = min(pay, int(boy[t]) - kota[t])
            kota[t] += ekle
            kalan -= ekle
        aktif = [t for t in aktif if kota[t] < boy[t]]
    parcalar = [
        df[df["tur_kod"] == t].sample(n=k, random_state=seed) for t, k in kota.items() if k > 0
    ]
    return pd.concat(parcalar).sort_values(["tur_kod", "tarih"]).reset_index(drop=True)


# --------------------------------------------------------------------------- belgeler


def _md(df: pd.DataFrame) -> str:
    d = df.copy()
    for c in d.columns:
        if d[c].dtype.kind == "f":
            d[c] = d[c].map(lambda x: "" if pd.isna(x) else f"{x:.3f}")
    baslik = "| " + " | ".join(map(str, d.columns)) + " |"
    ayrac = "|" + "|".join("---" for _ in d.columns) + "|"
    govde = ["| " + " | ".join(map(str, r)) + " |" for r in d.astype(object).to_numpy()]
    return "\n".join([baslik, ayrac, *govde])


def katalog_oku(conn: psycopg.Connection) -> pd.DataFrame:
    return sorgu_df(
        conn,
        """SELECT o.id, t.kod AS tur_kod, t.ust_tur, a.kod AS aktor_kod, o.tarih, o.etkili_tarih,
                  o.baslik, o.kaynak, o.kaynak_url
           FROM olay o JOIN olay_turu t ON t.id = o.tur_id
           LEFT JOIN aktor a ON a.id = o.aktor_id
           WHERE o.kaynak <> ALL(%(haric)s) ORDER BY o.tarih, o.id""",
        params={"haric": yukle("esikler")["olay_motoru"]["havuz_disi_kaynaklar"]},
        tarih_sutunlari=("tarih", "etkili_tarih"),
    )


def fiyat_oku(conn: psycopg.Connection) -> pd.Series:
    df = sorgu_df(
        conn,
        """SELECT g.tarih, g.kapanis FROM gunluk_fiyat g JOIN urun u ON u.id = g.urun_id
           WHERE u.kod = 'XAUTRY' ORDER BY g.tarih""",
        tarih_sutunlari=("tarih",),
    )
    return pd.Series(df["kapanis"].to_numpy(float), index=pd.DatetimeIndex(df["tarih"]))


def docs_uret(conn: psycopg.Connection) -> None:
    kat = katalog_oku(conn)
    tum_turler = [t["kod"] for t in yukle("olay_turleri")["olay_turleri"]]
    tur = (
        kat.groupby("tur_kod")
        .agg(olay=("id", "size"), ilk=("tarih", "min"), son=("tarih", "max"))
        .reindex(tum_turler)
        .fillna({"olay": 0})
    )
    tur["olay"] = tur["olay"].astype(int)
    tur_tablo = tur.reset_index(names="tur_kod")
    for c in ("ilk", "son"):
        tur_tablo[c] = tur_tablo[c].dt.date.astype(str).replace("NaT", "")
    kay = (
        kat.groupby("kaynak")
        .agg(olay=("id", "size"), ilk=("tarih", "min"), son=("tarih", "max"))
        .reset_index()
    )
    for c in ("ilk", "son"):
        kay[c] = kay[c].dt.date.astype(str)
    en1 = int((tur["olay"] >= 1).sum())
    en8 = int((tur["olay"] >= MIN_OLAY).sum())
    tut = ust_tur_tutarlilik(kat, fiyat_oku(conn))
    print(tut.to_string(index=False, float_format=lambda x: f"{x:.3f}"))
    karar = tut.groupby("ust_tur")["karar"].first()
    kararlar = pd.DataFrame({"ust_tur": karar.index, "karar": karar.to_numpy()})
    mevcut = yukle("esikler")["ust_tur_birlestirme"]
    kararlar["mevcut_birlestirme"] = kararlar["ust_tur"].map(lambda u: mevcut.get(u, ""))
    kararlar["oneri"] = kararlar["karar"].map(
        {"tutarli": "AÇ", "tutarsiz": "KAPALI", "yetersiz_veri": "mevcut kalsın (veri yetersiz)"}
    )
    metin = f"""# Olay kataloğu özeti

Otomatik üretildi (`python -m ml.events.seed_catalog`). Toplam olay: **{len(kat)}**;
en az 1 olayı olan tür: **{en1}/{len(tum_turler)}**;
en az {MIN_OLAY} olayı olan tür: **{en8}/{len(tum_turler)}**.

## Tür bazında

{_md(tur_tablo)}

## Kaynak bazında

{_md(kay)}

## Üst tür tutarlılık kontrolü (birleştirme önerisi)

r = ln(G[t_b+h]/G[t_b]), h = 1 ve 5 iş günü; yalnızca ≥{MIN_OLAY} olaylı alt türler. Tutarlı =
nitelikli alt türlerin hepsi iki ufukta da yon_orani'nin 0,5'in aynı tarafında.
`config/esikler.yaml` bu belge tarafından DEĞİŞTİRİLMEZ; öneri ekip kararına sunulur.

{_md(tut)}

{_md(kararlar)}

## Üretim kuralları ve zaman varsayımları

* **GPR sıçraması** (`gpr`): GPRD_THREAT → jeopolitik_tehdit, GPRD_ACT → jeopolitik_eylem. Gün d,
  değeri d'den ÖNCEKİ 250 gözlemin %95 yüzdeliğini aşarsa sıçramadır (pencere d'yi içermez).
  5 takvim günü içindeki ardışık sıçramalar tek episoda (ilk gün) indirilir. Endeks d günü
  gazetelerinden hesaplanır → **d günü 23:59 TSİ'de bilinir**; t_b = sonraki TR iş günü.
* **Ticaret gerilimi** (`tpu`): Caldara–Iacoviello günlük TPU (`TPUD_index`, TPU_DAILY sayfası,
  {turet.TPU_DOSYA_URL}), 2015-01-01 → 2026-12-07 günlük; aynı sıçrama kuralı ve 23:59 TSİ.
* **Finansal stres** (`yfinance`): VIX log değişimi ≥ 0,20 VEYA XLF log getirisi ≤ −0,035;
  ABD kapanışı 16:00 America/New_York'ta bilinir; 5 gün episod tekilleştirme.
* **ABD makro vekili** (`makro_vekil`, **ekip onayı bekliyor**): konsensüs verisi YOKTUR; bu bir
  gerçek "beklenti sürprizi" değil, açıklama günü DGS2 günlük değişim işaretidir (>0 → beklenti
  üstü, <0 → altı, 0 → atlanır). Açıklama 08:30 ET olsa da DGS2(d) kapanışta
  kesinleşir; sınıflandırma bilgisi ABD kapanışına (d, 16:00 ET) uzandığı için bilinme anı
  **16:00 America/New_York** alınmıştır (t_b = d'den sonraki ilk TR iş günü);
  getiri penceresi sınıflandırma bilgisiyle çakışmaz.
  Açıklama tarihleri resmî BLS arşivinden (`config/katalog/abd_makro_takvim.csv`, kaynak_url:
  `news.release/archives/cpi_MMDDYYYY.htm`, `empsit_MMDDYYYY.htm`). Arşiv sayfasında Ocak 2015'te
  yayımlanan iki açıklama (TÜFE 16.01.2015, NFP 09.01.2015) listelenmediği için yoktur; Ekim 2025
  TÜFE ve Ekim 2025 NFP hükümet kapanışı nedeniyle yayımlanmamıştır.
* t_b: `event_engine.etkili_tarih` (kesim 15:30 TSİ; TR tatil takvimi 2015–2027).
"""
    (DOCS / "katalog_ozet.md").write_text(metin, encoding="utf-8")
    ornek = dengeli_ornek(kat.dropna(subset=["tarih"]), 100, 42)
    cikti = ornek[["id", "tur_kod", "aktor_kod", "tarih", "baslik", "kaynak", "kaynak_url"]].copy()
    cikti["tarih"] = cikti["tarih"].dt.date.astype(str)
    for c in ("etiket_dogru", "denetleyen", "not"):
        cikti[c] = ""
    cikti.to_csv(DOCS / "olay_denetim_ornegi.csv", index=False, encoding="utf-8-sig")
    log(f"docs yazıldı: {len(kat)} olay, denetim örneği {len(cikti)} satır")


# --------------------------------------------------------------------------- CLI


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Olay kataloğunu üret ve DB'ye yaz")
    ap.add_argument("--kuru", action="store_true", help="yazma; işlemi geri al")
    ap.add_argument("--docs-yok", action="store_true", help="docs/ dosyalarını üretme")
    a = ap.parse_args(argv)
    takvim = tr_is_gunleri("2015-01-01", "2027-12-31")
    with baglan() as conn:
        tur_id = dict(conn.execute("SELECT kod, id FROM olay_turu").fetchall())
        aktor_id = dict(conn.execute("SELECT kod, id FROM aktor").fetchall())
        ham = pd.concat([turetilmis_satirlar(conn), resmi_csvler()], ignore_index=True)
        df = hazirla(ham, takvim, tur_id, aktor_id)
        sayac = olay_yaz(conn, df)
        n_takvim = takvim_yaz(conn, aktor_id)
        print(sayac.to_string())
        print(
            f"TOPLAM: eklendi={sayac['eklendi'].sum()} güncellendi={sayac['guncellendi'].sum()} "
            f"aynı={sayac['ayni'].sum()} satır={len(df)}; takvim satırı={n_takvim}"
        )
        if a.kuru:
            conn.rollback()
            log("--kuru: geri alındı")
            return 0
        conn.commit()
        if not a.docs_yok:
            docs_uret(conn)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
