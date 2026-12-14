"""Basit SQL migration çalıştırıcısı.

Kullanım:
    python -m db.migrate            # uygulanmamış migration'ları sırayla uygular
    python -m db.migrate --durum    # uygulanan / bekleyen dosyaları listeler (yazmaz)

db/migrations/*.sql dosyaları ad sırasıyla uygulanır. Her dosya kendi BEGIN/COMMIT
bloğunu içerir; dosya metni tek seferde çalıştırılır ve başarılı olunca sema_gecmisi
tablosuna kaydedilir. Hata olursa çalıştırıcı durur ve sıfırdan farklı kod döner.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import psycopg

from ml.common.db import baglan

KOK = Path(__file__).resolve().parent
MIGRASYON_DIZINI = KOK / "migrations"
# Bu dosya, sema_gecmisi oluşturulmadan önce veritabanına zaten uygulanmış kabul edilir.
BASLANGIC_DOSYASI = "001_init.sql"

_TABLO_SQL = """
CREATE TABLE IF NOT EXISTS sema_gecmisi (
    dosya       TEXT PRIMARY KEY,
    uygulama_t  TIMESTAMPTZ NOT NULL DEFAULT now()
)
"""


def migrasyon_dosyalari() -> list[Path]:
    """db/migrations altındaki *.sql dosyaları ad sırasıyla."""
    return sorted(MIGRASYON_DIZINI.glob("*.sql"), key=lambda p: p.name)


def _tablo_var_mi(conn: psycopg.Connection, ad: str) -> bool:
    with conn.cursor() as cur:
        cur.execute("SELECT to_regclass(%s) IS NOT NULL", (f"public.{ad}",))
        return bool(cur.fetchone()[0])


def uygulananlar(conn: psycopg.Connection) -> set[str]:
    """Uygulanmış migration dosya adları.

    sema_gecmisi yoksa ya da boşsa ve `urun` tablosu varsa (mevcut şema) 001 uygulanmış sayılır.
    """
    kayitlar: set[str] = set()
    if _tablo_var_mi(conn, "sema_gecmisi"):
        with conn.cursor() as cur:
            cur.execute("SELECT dosya FROM sema_gecmisi")
            kayitlar = {satir[0] for satir in cur.fetchall()}
    if not kayitlar and _tablo_var_mi(conn, "urun"):
        kayitlar = {BASLANGIC_DOSYASI}
    return kayitlar


def _durum_yaz(conn: psycopg.Connection) -> None:
    kayitlar = uygulananlar(conn)
    for dosya in migrasyon_dosyalari():
        durum = "uygulandi" if dosya.name in kayitlar else "bekliyor"
        print(f"{durum:10} {dosya.name}")


def _uygula(conn: psycopg.Connection) -> int:
    # Tabloyu oluştur; boşsa ve mevcut şema varsa başlangıç dosyasını kaydet (tekrar çalıştırmaz).
    conn.execute(_TABLO_SQL)
    with conn.cursor() as cur:
        cur.execute("SELECT count(*) FROM sema_gecmisi")
        bos = cur.fetchone()[0] == 0
    if bos and _tablo_var_mi(conn, "urun") and (MIGRASYON_DIZINI / BASLANGIC_DOSYASI).exists():
        conn.execute("INSERT INTO sema_gecmisi (dosya) VALUES (%s)", (BASLANGIC_DOSYASI,))
        print(f"mevcut şema: {BASLANGIC_DOSYASI} uygulanmış olarak kaydedildi (çalıştırılmadı)")

    kayitlar = uygulananlar(conn)
    bekleyen = [d for d in migrasyon_dosyalari() if d.name not in kayitlar]
    if not bekleyen:
        print("bekleyen migration yok")
        return 0

    for dosya in bekleyen:
        sql = dosya.read_text(encoding="utf-8")
        try:
            # Dosya kendi BEGIN/COMMIT bloğunu içerir; autocommit ile tek seferde çalışır.
            conn.execute(sql)
        except psycopg.Error as hata:
            print(f"HATA: {dosya.name} uygulanamadı: {hata}", file=sys.stderr)
            return 1
        conn.execute("INSERT INTO sema_gecmisi (dosya) VALUES (%s)", (dosya.name,))
        print(f"uygulandı: {dosya.name}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="SQL migration çalıştırıcısı")
    parser.add_argument(
        "--durum", action="store_true", help="uygulanan ve bekleyen migration'ları listele"
    )
    args = parser.parse_args(argv)

    try:
        conn = baglan(autocommit=True)
    except (RuntimeError, psycopg.Error) as hata:
        print(f"HATA: veritabanına bağlanılamadı: {hata}", file=sys.stderr)
        return 1

    with conn:
        try:
            if args.durum:
                _durum_yaz(conn)
                return 0
            return _uygula(conn)
        except psycopg.Error as hata:
            print(f"HATA: {hata}", file=sys.stderr)
            return 1


if __name__ == "__main__":
    sys.exit(main())
