"""Boş bir veri tabanını (ör. Neon) sıfırdan kurar ve doldurur.

Adımlar (hepsi tekrar çalıştırılabilir):
  1. db.migrate                         — şema
  2. ml.events.seed_reference           — olay türleri ve aktörler
  3. ml.ingest.calistir --baslangic     — 2015'ten bugüne veri
  4. ml.events.seed_catalog             — olay kataloğu + 2027 takvimi
  5. ml.events.olay_isle --hepsi --yeniden --kuru — motor sonuçları ve etki yorumları
  6. ml.pipeline.daily_run --veri-cekme-yok      — güncel tahmin

Kullanım (hedef bağlantı dizesi ortam değişkeninden okunur, ekrana yazılmaz):
  python -m ml.pipeline.ilk_kurulum --hedef-degisken NEON_DATABASE_URL
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import time

from ml.common.ayarlar import KOK, ortam
from ml.common.durum import gunluk_ayarla

ADIMLAR = [
    ["db.migrate"],
    ["ml.events.seed_reference"],
    ["ml.ingest.calistir", "--baslangic", "2015-01-01"],
    ["ml.events.seed_catalog"],
    ["ml.events.olay_isle", "--hepsi", "--yeniden", "--kuru"],
    ["ml.pipeline.daily_run", "--veri-cekme-yok"],
]


def main() -> None:
    gunluk_ayarla()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument(
        "--hedef-degisken", default="DATABASE_URL", help="bağlantı dizesini tutan değişken"
    )
    ap.add_argument(
        "--baslangic-adimi", type=int, default=1, help="1–6; yarıda kalan kurulumu sürdür"
    )
    a = ap.parse_args()

    # Şema/DDL ve toplu yükleme için Neon'un pooler'sız (doğrudan) uç noktası kullanılır.
    hedef = ortam(a.hedef_degisken).strip().strip("<>").replace("-pooler.", ".", 1)
    env = dict(os.environ, DATABASE_URL=hedef, PYTHONIOENCODING="utf-8")
    for no, adim in enumerate(ADIMLAR, start=1):
        if no < a.baslangic_adimi:
            continue
        print(f"\n=== Adım {no}/{len(ADIMLAR)}: python -m {' '.join(adim)} ===", flush=True)
        t0 = time.perf_counter()
        r = subprocess.run([sys.executable, "-m", *adim], cwd=KOK, env=env, check=False)
        print(
            f"--- Adım {no} bitti: çıkış {r.returncode}, {time.perf_counter() - t0:.0f} sn",
            flush=True,
        )
        if r.returncode != 0:
            sys.exit(f"Adım {no} başarısız; düzeltip --baslangic-adimi {no} ile sürdürün.")
    print("\nKurulum tamamlandı.")


if __name__ == "__main__":
    main()
