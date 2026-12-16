"""PostgreSQL erişimi ve idempotent upsert yardımcıları.

Tüm yazıcılar yeniden çalıştırılabilir: aynı (kod, tarih) tekrar yazılırsa
değer güncellenir, kopya oluşmaz.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date, datetime

import pandas as pd
import psycopg

from ml.common.ayarlar import ortam


def baglan(autocommit: bool = False) -> psycopg.Connection:
    """DATABASE_URL ile bağlanır (Neon'da pooler olmayan uç nokta önerilir).

    Geçersiz bağlantı dizesinde psycopg hatası dizeyi (parola dahil) mesajına koyar; bu yüzden
    hata mesajı burada bilinçli olarak gizlenir.
    """
    try:
        return psycopg.connect(ortam("DATABASE_URL"), autocommit=autocommit, connect_timeout=30)
    except psycopg.ProgrammingError:
        raise RuntimeError(
            "DATABASE_URL biçimi geçersiz (değer güvenlik için gösterilmez)"
        ) from None


@dataclass(frozen=True)
class GostergeSatiri:
    kod: str
    tarih: date
    deger: float
    kaynak: str
    yayin_t: datetime | None = None


_GOSTERGE_SQL = """
INSERT INTO gosterge (kod, tarih, deger, kaynak, yayin_t)
VALUES (%s, %s, %s, %s, %s)
ON CONFLICT (kod, tarih) DO UPDATE
SET deger = EXCLUDED.deger,
    kaynak = EXCLUDED.kaynak,
    yayin_t = COALESCE(gosterge.yayin_t, EXCLUDED.yayin_t),
    guncelleme_t = now()
WHERE gosterge.deger IS DISTINCT FROM EXCLUDED.deger
   OR gosterge.kaynak IS DISTINCT FROM EXCLUDED.kaynak
"""


def gosterge_yaz(conn: psycopg.Connection, satirlar: Iterable[GostergeSatiri]) -> int:
    """gosterge tablosuna upsert. Yazılan/değişen satır sayısını döndürür.

    yayin_t ilk yazımda korunur (sonraki revizyonlar ilk yayın anını değiştirmez).
    """
    veri = [(s.kod, s.tarih, float(s.deger), s.kaynak, s.yayin_t) for s in satirlar]
    if not veri:
        return 0
    with conn.cursor() as cur:
        cur.executemany(_GOSTERGE_SQL, veri)
        return cur.rowcount if cur.rowcount is not None else len(veri)


_FIYAT_SQL = """
INSERT INTO gunluk_fiyat (urun_id, tarih, kapanis, kaynak)
VALUES ((SELECT id FROM urun WHERE kod = %s), %s, %s, %s)
ON CONFLICT (urun_id, tarih) DO UPDATE
SET kapanis = EXCLUDED.kapanis, kaynak = EXCLUDED.kaynak, guncelleme_t = now()
WHERE gunluk_fiyat.kapanis IS DISTINCT FROM EXCLUDED.kapanis
   OR gunluk_fiyat.kaynak IS DISTINCT FROM EXCLUDED.kaynak
"""


def fiyat_yaz(
    conn: psycopg.Connection, urun_kod: str, satirlar: Sequence[tuple[date, float, str]]
) -> int:
    """gunluk_fiyat upsert. satirlar: (tarih, kapanis, kaynak)."""
    if not satirlar:
        return 0
    with conn.cursor() as cur:
        cur.executemany(_FIYAT_SQL, [(urun_kod, t, float(k), kay) for t, k, kay in satirlar])
        return cur.rowcount if cur.rowcount is not None else len(satirlar)


def son_tarih(conn: psycopg.Connection, kod: str) -> date | None:
    """Bir göstergenin veri tabanındaki son tarihi (artımlı çekim için)."""
    with conn.cursor() as cur:
        cur.execute("SELECT max(tarih) FROM gosterge WHERE kod = %s", (kod,))
        row = cur.fetchone()
        return row[0] if row else None


def sorgu_df(
    conn: psycopg.Connection, sql: str, params: dict | None = None, tarih_sutunlari=()
) -> pd.DataFrame:
    """SELECT sonucunu DataFrame olarak döndürür (pandas.read_sql uyarısı olmadan)."""
    with conn.cursor() as cur:
        cur.execute(sql, params or {})
        sutunlar = [d.name for d in cur.description]
        df = pd.DataFrame(cur.fetchall(), columns=sutunlar)
    for s in tarih_sutunlari:
        df[s] = pd.to_datetime(df[s]).astype("datetime64[ns]")
    return df
