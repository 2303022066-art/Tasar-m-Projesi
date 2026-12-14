"""Olay türü ve aktör referans verisini (config/*.yaml) veritabanına yükler.

Kullanım:
    python -m ml.events.seed_reference

Yeniden çalıştırılabilir: aynı YAML ikinci kez yüklenirse hiçbir satır eklenmez.
YAML'da bulunmayan ama veritabanındaki tür/aktör silinmez; aktif=false yapılır.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any

import psycopg

from ml.common import durum
from ml.common.ayarlar import yukle
from ml.common.db import baglan

log = logging.getLogger("gram_altin")


@dataclass(frozen=True)
class OlayTuruSatiri:
    kod: str
    ad: str
    ust_tur: str
    eylem_yonu: str


@dataclass(frozen=True)
class AktorSatiri:
    kod: str
    ad: str
    kategori: str
    unvan: str | None
    kurum_kod: str | None
    anahtar_kelimeler: list[str] = field(default_factory=list)
    aktif: bool = True


@dataclass
class SeedSonucu:
    olay_turu_eklenen: int = 0
    olay_turu_guncellenen: int = 0
    olay_turu_pasiflestirilen: int = 0
    aktor_eklenen: int = 0
    aktor_guncellenen: int = 0
    aktor_pasiflestirilen: int = 0

    def ozet(self) -> str:
        return (
            f"olay_turu: eklenen={self.olay_turu_eklenen} "
            f"guncellenen={self.olay_turu_guncellenen} "
            f"pasiflestirilen={self.olay_turu_pasiflestirilen}\n"
            f"aktor: eklenen={self.aktor_eklenen} "
            f"guncellenen={self.aktor_guncellenen} "
            f"pasiflestirilen={self.aktor_pasiflestirilen}"
        )


def _tekil_kontrol(kodlar: list[str], ad: str) -> None:
    tekrar = sorted({k for k in kodlar if kodlar.count(k) > 1})
    if tekrar:
        raise ValueError(f"{ad} kodları tekil olmalı, tekrar edenler: {tekrar}")


def olay_turu_satirlari(veri: dict[str, Any]) -> list[OlayTuruSatiri]:
    """config/olay_turleri.yaml içeriğini (yüklenmiş sözlük) satırlara çevirir."""
    satirlar = [
        OlayTuruSatiri(
            kod=t["kod"],
            ad=t["ad"],
            ust_tur=t["ust_tur"],
            eylem_yonu=t["eylem_yonu"],
        )
        for t in veri["olay_turleri"]
    ]
    _tekil_kontrol([s.kod for s in satirlar], "olay_turu")
    return satirlar


def aktor_satirlari(veri: dict[str, Any]) -> list[AktorSatiri]:
    """config/aktorler.yaml içeriğini (yüklenmiş sözlük) satırlara çevirir."""
    satirlar = [
        AktorSatiri(
            kod=a["kod"],
            ad=a["ad"],
            kategori=a["kategori"],
            unvan=a.get("unvan"),
            kurum_kod=a.get("kurum_kod"),
            anahtar_kelimeler=list(a.get("anahtar_kelimeler") or []),
            aktif=bool(a.get("aktif", True)),
        )
        for a in veri["aktorler"]
    ]
    kodlar = [s.kod for s in satirlar]
    _tekil_kontrol(kodlar, "aktor")
    for s in satirlar:
        if s.kurum_kod is not None and s.kurum_kod not in kodlar:
            raise ValueError(f"{s.kod}: kurum_kod '{s.kurum_kod}' aktorler.yaml'da yok")
    return satirlar


# RETURNING (xmax = 0): yeni eklenen satırda True, güncellenen satırda False döner.
# Değişmeyen satır WHERE koşulu nedeniyle hiç dönmez (idempotent sayım).
_OLAY_TURU_SQL = """
INSERT INTO olay_turu (kod, ad, ust_tur, eylem_yonu, aktif)
VALUES (%s, %s, %s, %s, true)
ON CONFLICT (kod) DO UPDATE
SET ad = EXCLUDED.ad,
    ust_tur = EXCLUDED.ust_tur,
    eylem_yonu = EXCLUDED.eylem_yonu,
    aktif = true
WHERE (olay_turu.ad, olay_turu.ust_tur, olay_turu.eylem_yonu, olay_turu.aktif)
      IS DISTINCT FROM (EXCLUDED.ad, EXCLUDED.ust_tur, EXCLUDED.eylem_yonu, true)
RETURNING (xmax = 0)
"""

# Birinci geçiş: kurum_id hariç tüm alanlar. Kurumlar bu geçişte oluşur.
_AKTOR_SQL = """
INSERT INTO aktor (kod, ad, kategori, unvan, anahtar_kelimeler, aktif)
VALUES (%s, %s, %s, %s, %s, %s)
ON CONFLICT (kod) DO UPDATE
SET ad = EXCLUDED.ad,
    kategori = EXCLUDED.kategori,
    unvan = EXCLUDED.unvan,
    anahtar_kelimeler = EXCLUDED.anahtar_kelimeler,
    aktif = EXCLUDED.aktif,
    guncelleme_t = now()
WHERE (aktor.ad, aktor.kategori, aktor.unvan, aktor.anahtar_kelimeler, aktor.aktif)
      IS DISTINCT FROM
      (EXCLUDED.ad, EXCLUDED.kategori, EXCLUDED.unvan, EXCLUDED.anahtar_kelimeler, EXCLUDED.aktif)
RETURNING kod, (xmax = 0)
"""

# İkinci geçiş: kurum_kod → kurum_id. Kurumlar birinci geçişte var olduğundan çözülebilir.
_AKTOR_KURUM_SQL = """
UPDATE aktor
SET kurum_id = (SELECT k.id FROM aktor k WHERE k.kod = %s),
    guncelleme_t = now()
WHERE kod = %s
  AND kurum_id IS DISTINCT FROM (SELECT k.id FROM aktor k WHERE k.kod = %s)
RETURNING kod
"""

_PASIFLESTIR_SQL = {
    "olay_turu": """
        UPDATE olay_turu SET aktif = false
        WHERE aktif AND kod <> ALL(%s)
        RETURNING kod
    """,
    "aktor": """
        UPDATE aktor SET aktif = false, guncelleme_t = now()
        WHERE aktif AND kod <> ALL(%s)
        RETURNING kod
    """,
}


def _olay_turlerini_yaz(
    conn: psycopg.Connection, satirlar: list[OlayTuruSatiri], sonuc: SeedSonucu
) -> None:
    with conn.cursor() as cur:
        for s in satirlar:
            cur.execute(_OLAY_TURU_SQL, (s.kod, s.ad, s.ust_tur, s.eylem_yonu))
            satir = cur.fetchone()
            if satir is None:
                continue  # değişiklik yok
            if satir[0]:
                sonuc.olay_turu_eklenen += 1
            else:
                sonuc.olay_turu_guncellenen += 1
        cur.execute(_PASIFLESTIR_SQL["olay_turu"], ([s.kod for s in satirlar],))
        sonuc.olay_turu_pasiflestirilen = len(cur.fetchall())


def _aktorleri_yaz(
    conn: psycopg.Connection, satirlar: list[AktorSatiri], sonuc: SeedSonucu
) -> None:
    eklenen: set[str] = set()
    guncellenen: set[str] = set()
    with conn.cursor() as cur:
        # 1. geçiş: kurumlar ve kişiler (kurum_id henüz yok)
        for s in satirlar:
            cur.execute(
                _AKTOR_SQL,
                (s.kod, s.ad, s.kategori, s.unvan, s.anahtar_kelimeler, s.aktif),
            )
            satir = cur.fetchone()
            if satir is None:
                continue  # değişiklik yok
            if satir[1]:
                eklenen.add(s.kod)
            else:
                guncellenen.add(s.kod)
        # 2. geçiş: kurum_kod → kurum_id (kurum_kod yoksa NULL)
        for s in satirlar:
            cur.execute(_AKTOR_KURUM_SQL, (s.kurum_kod, s.kod, s.kurum_kod))
            if cur.fetchone() is not None and s.kod not in eklenen:
                guncellenen.add(s.kod)
        cur.execute(_PASIFLESTIR_SQL["aktor"], ([s.kod for s in satirlar],))
        sonuc.aktor_pasiflestirilen = len(cur.fetchall())
    sonuc.aktor_eklenen = len(eklenen)
    sonuc.aktor_guncellenen = len(guncellenen)


def seed_et(conn: psycopg.Connection) -> SeedSonucu:
    """YAML referans verisini bağlantıdaki işlem içinde upsert eder. Commit çağırana aittir."""
    sonuc = SeedSonucu()
    _olay_turlerini_yaz(conn, olay_turu_satirlari(yukle("olay_turleri")), sonuc)
    _aktorleri_yaz(conn, aktor_satirlari(yukle("aktorler")), sonuc)
    return sonuc


def main() -> int:
    durum.gunluk_ayarla()
    try:
        with baglan() as conn:  # çıkışta commit; hata olursa rollback
            sonuc = seed_et(conn)
    except (RuntimeError, ValueError, psycopg.Error) as hata:
        log.error("Referans verisi yüklenemedi: %s", hata)
        return 1
    print(sonuc.ozet())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
