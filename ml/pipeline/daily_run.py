"""Günlük hat: veri çekimi → canlı tahmin → tahmin tablosuna yazım → gerçekleşen güncelleme.

python -m ml.pipeline.daily_run [--veri-cekme-yok] [--kuru]
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import sys
from datetime import date

import pandas as pd
import psycopg
from psycopg.types.json import Jsonb

from ml.common.ayarlar import yukle
from ml.common.db import baglan
from ml.common.durum import KaynakDurumu, gunluk_ayarla
from ml.common.zaman import bugun_tsi
from ml.features.build_features import veri_seti
from ml.features.calendar_align import tr_is_gunleri
from ml.models.predict import canli_tahminler
from ml.models.train_backtest import OZET_YOLU, model_matrisi

log = logging.getLogger("gram_altin.daily_run")

URUN = "XAUTRY"

_UPSERT_SQL = """
INSERT INTO tahmin (
    urun_id, tarih, ufuk_gun, hedef_tarih, yon_olasiligi, alt_sinir, tipik_getiri, ust_sinir,
    ornek_sayisi, yukari_orani, benzer_olaylar_json, kanal_aciklama, model_surumu,
    saf_modeli_gecti, veri_durumu
)
VALUES (
    (SELECT id FROM urun WHERE kod = %(urun)s), %(tarih)s, %(ufuk_gun)s, %(hedef_tarih)s,
    %(yon_olasiligi)s, %(alt_sinir)s, %(tipik_getiri)s, %(ust_sinir)s, %(ornek_sayisi)s,
    %(yukari_orani)s, %(benzer_olaylar_json)s, %(kanal_aciklama)s, %(model_surumu)s,
    %(saf_modeli_gecti)s, %(veri_durumu)s
)
ON CONFLICT (urun_id, tarih, ufuk_gun) DO UPDATE SET
    hedef_tarih = EXCLUDED.hedef_tarih,
    yon_olasiligi = EXCLUDED.yon_olasiligi,
    alt_sinir = EXCLUDED.alt_sinir,
    tipik_getiri = EXCLUDED.tipik_getiri,
    ust_sinir = EXCLUDED.ust_sinir,
    ornek_sayisi = EXCLUDED.ornek_sayisi,
    yukari_orani = EXCLUDED.yukari_orani,
    benzer_olaylar_json = EXCLUDED.benzer_olaylar_json,
    kanal_aciklama = EXCLUDED.kanal_aciklama,
    model_surumu = EXCLUDED.model_surumu,
    saf_modeli_gecti = EXCLUDED.saf_modeli_gecti,
    veri_durumu = EXCLUDED.veri_durumu
"""
# gerceklesen_getiri bilerek güncellenmez: yeniden çalıştırma gerçekleşen değeri silmez.

_GERCEKLESEN_SQL = """
UPDATE tahmin t
SET gerceklesen_getiri = ln(h.kapanis / b.kapanis)
FROM gunluk_fiyat b, gunluk_fiyat h
WHERE t.gerceklesen_getiri IS NULL
  AND b.urun_id = t.urun_id AND b.tarih = t.tarih
  AND h.urun_id = t.urun_id AND h.tarih = t.hedef_tarih
"""


def tahmin_yaz(conn: psycopg.Connection, satirlar: list[dict], veri_durumu: dict) -> int:
    """Tahminleri idempotent upsert eder (aynı gün tekrar çalışırsa 2 satır kalır)."""
    with conn.cursor() as cur:
        for s in satirlar:
            p = {**s, "urun": URUN, "veri_durumu": Jsonb(veri_durumu)}
            for alan in ("benzer_olaylar_json", "kanal_aciklama"):
                p[alan] = None if s[alan] is None else Jsonb(s[alan])
            cur.execute(_UPSERT_SQL, p)
    return len(satirlar)


def gerceklesen_guncelle(conn: psycopg.Connection) -> int:
    """Hedef tarihi kapanışı oluşmuş tahminlerin gerçekleşen log getirisini doldurur."""
    with conn.cursor() as cur:
        cur.execute(_GERCEKLESEN_SQL)
        return cur.rowcount


def son_beklenen_gun() -> pd.Timestamp:
    """TSİ'ye göre bugünden kesin önceki son TR iş günü."""
    bugun = pd.Timestamp(bugun_tsi())
    return tr_is_gunleri(bugun - pd.Timedelta(days=15), bugun - pd.Timedelta(days=1))[-1]


def ozet_metni(satirlar: list[dict], veri_durumu: dict) -> str:
    out = ["Günlük tahmin özeti (olasılıksal çıktı; yatırım tavsiyesi değildir)"]
    for s in satirlar:
        q = [f"{100 * s[k]:+.2f}%" for k in ("alt_sinir", "tipik_getiri", "ust_sinir")]
        out.append(
            f"  h={s['ufuk_gun']}: {s['tarih']} -> {s['hedef_tarih']} | "
            f"yön olasılığı (yukarı) {s['yon_olasiligi']:.3f} | "
            f"Q10/Q50/Q90 {q[0]} / {q[1]} / {q[2]} | "
            f"saf modeli geçti: {s['saf_modeli_gecti']} | model: {s['model_surumu']}"
        )
    out.append(f"  veri durumu: {json.dumps(veri_durumu, ensure_ascii=False)}")
    return "\n".join(out)


def main() -> None:
    gunluk_ayarla()
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--veri-cekme-yok", action="store_true")
    ap.add_argument("--kuru", action="store_true", help="tahminleri yazdır, veri tabanına yazma")
    a = ap.parse_args()

    durum = KaynakDurumu()
    if not a.veri_cekme_yok:
        from ml.ingest.calistir import hepsini_calistir

        with baglan() as conn:
            hepsini_calistir(conn, None, date.today(), durum)
            conn.commit()
        print(durum.ozet())
    veri_durumu: dict[str, str] = dict(durum.durumlar)

    ayar = yukle("model")
    if not OZET_YOLU.exists():
        log.error("Geri test özeti yok: önce python -m ml.models.train_backtest")
        sys.exit(1)
    ozet = json.loads(OZET_YOLU.read_text(encoding="utf-8"))

    _, _, panel, X, y = veri_seti(ayar["veri"]["baslangic"])
    vs = model_matrisi(X, y, ayar["veri"]["haric_ozellikler"])
    if vs.X.empty:
        log.error("Tam özellikli satır yok; tahmin üretilemedi")
        sys.exit(1)
    son = vs.X.index[-1]
    beklenen = son_beklenen_gun()
    if son < beklenen:
        veri_durumu["guncellik"] = f"bayat:{son.date()}"
        log.warning("Veri bayat: son satır %s, beklenen %s", son.date(), beklenen.date())
    else:
        veri_durumu["guncellik"] = "ok"

    satirlar = canli_tahminler(vs, panel, ayar, ozet)
    if not satirlar:
        log.error("Tahmin üretilemedi")
        sys.exit(1)

    metin = ozet_metni(satirlar, veri_durumu)
    if a.kuru:
        print(metin)
        return
    with baglan() as conn:
        tahmin_yaz(conn, satirlar, veri_durumu)
        guncellenen = gerceklesen_guncelle(conn)
        conn.commit()
    metin += f"\n  gerçekleşen getirisi güncellenen satır: {guncellenen}"
    print(metin)
    yol = os.environ.get("GITHUB_STEP_SUMMARY")
    if yol:
        with open(yol, "a", encoding="utf-8") as f:
            f.write("## Günlük tahmin\n\n```\n" + metin + "\n```\n")


if __name__ == "__main__":
    main()
