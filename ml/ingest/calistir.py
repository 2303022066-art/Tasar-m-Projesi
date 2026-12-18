"""Tüm veri çekimlerini sırayla çalıştıran orkestratör.

python -m ml.ingest.calistir [--baslangic YYYY-MM-DD] [--bitis YYYY-MM-DD]
Eksik/bozuk bir modül hattı düşürmez; atlandı olarak işaretlenir.
"""

from __future__ import annotations

import argparse
import importlib
import logging
import os
import sys
from datetime import date, timedelta

from ml.common.db import baglan, son_tarih
from ml.common.durum import ATLANDI, KaynakDurumu, gunluk_ayarla

log = logging.getLogger("gram_altin.calistir")

# Sıra: gram ve tahmin için şart olanlar önce (ons + kur → gram); yavaş/kırılgan
# dış kaynaklar (FRED, GPR) sonra. Böylece onların gecikmesi iş sınırını doldurmaz.
MODULLER = ("market", "tcmb_evds", "gram", "fred", "gpr")
VARSAYILAN_BASLANGIC = date(2015, 1, 1)


def _baslangic(conn, mod, verilen: date | None) -> date:
    if verilen:
        return verilen
    if hasattr(mod, "varsayilan_baslangic"):
        return mod.varsayilan_baslangic(conn)
    son = son_tarih(conn, "ONS_USD")
    return son - timedelta(days=10) if son else VARSAYILAN_BASLANGIC


def _adim_ozeti(satirlar: dict[str, int | None], ozet: str) -> str:
    md = ["## Veri çekimi", "", "| Modül | Yazılan satır |", "|---|---|"]
    md += [f"| {ad} | {'-' if n is None else n} |" for ad, n in satirlar.items()]
    md += ["", "```", ozet, "```"]
    return "\n".join(md) + "\n"


def hepsini_calistir(
    conn, baslangic: date | None, bitis: date, durum: KaynakDurumu
) -> dict[str, int | None]:
    """Tüm veri modüllerini sırayla çalıştırır (modül başına commit). Dönüş: modül → satır."""
    sayilar: dict[str, int | None] = {}
    for ad in MODULLER:
        try:
            mod = importlib.import_module(f"ml.ingest.{ad}")
            n = mod.cek(conn, _baslangic(conn, mod, baslangic), bitis, durum)
            conn.commit()
            sayilar[ad] = n
        except Exception as e:  # noqa: BLE001 — bozuk modül hattı düşürmez
            conn.rollback()
            sayilar[ad] = None
            durum.isaretle(ad, ATLANDI, f"{type(e).__name__}: {e}"[:500])
            log.error("Modül atlandı: %s — %s", ad, e)
    return sayilar


def main() -> None:
    gunluk_ayarla()
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--baslangic", type=date.fromisoformat)
    ap.add_argument("--bitis", type=date.fromisoformat)
    a = ap.parse_args()
    bit = a.bitis or date.today()
    durum = KaynakDurumu()
    with baglan() as conn:
        sayilar = hepsini_calistir(conn, a.baslangic, bit, durum)
    for ad, n in sayilar.items():
        print(f"{ad}: {'atlandı' if n is None else f'{n} satır'}")
    ozet = durum.ozet()
    print(ozet)
    yol = os.environ.get("GITHUB_STEP_SUMMARY")
    if yol:
        with open(yol, "a", encoding="utf-8") as f:
            f.write(_adim_ozeti(sayilar, ozet))
    sys.exit(1 if durum.hepsi_basarisiz else 0)


if __name__ == "__main__":
    main()
