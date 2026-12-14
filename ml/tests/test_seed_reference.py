"""Referans veri tohumlama (ml.events.seed_reference) testleri.

Saf testler YAML → satır dönüşümünü DB olmadan sınar. DB testi, DATABASE_URL
tanımlıysa çalışır; tohumlamayı iki kez çalıştırıp ikincisinde hiçbir değişiklik
olmadığını doğrular. İşlem sonunda rollback yapılır, veritabanı değişmez.
"""

from __future__ import annotations

import copy
import os

import pytest

from ml.common.ayarlar import yukle
from ml.common.db import baglan
from ml.events.seed_reference import aktor_satirlari, olay_turu_satirlari, seed_et

db_gerekli = pytest.mark.skipif(
    not os.environ.get("DATABASE_URL"), reason="DATABASE_URL tanımlı değil"
)


def test_olay_turu_satirlari_14_tur():
    satirlar = olay_turu_satirlari(yukle("olay_turleri"))
    assert len(satirlar) == 14
    fed = next(s for s in satirlar if s.kod == "fed_faiz_indirimi")
    assert fed.ust_tur == "parasal_gevseme"
    assert fed.eylem_yonu == "gevseme"


def test_aktor_satirlari_kurum_kodu_ve_anahtar_kelimeler():
    satirlar = aktor_satirlari(yukle("aktorler"))
    warsh = next(s for s in satirlar if s.kod == "kevin_warsh")
    assert warsh.kategori == "kisi"
    assert warsh.kurum_kod == "fed"
    assert "Kevin Warsh" in warsh.anahtar_kelimeler
    fed = next(s for s in satirlar if s.kod == "fed")
    assert fed.kurum_kod is None
    assert fed.aktif is True


def test_aktif_varsayilani_true():
    veri = {
        "aktorler": [
            {"kod": "x", "ad": "X", "kategori": "kurum", "kurum_kod": None},
        ]
    }
    (satir,) = aktor_satirlari(veri)
    assert satir.aktif is True
    assert satir.anahtar_kelimeler == []
    assert satir.unvan is None


def test_tekrar_eden_kod_hata_verir():
    veri = copy.deepcopy(yukle("olay_turleri"))
    veri["olay_turleri"].append(copy.deepcopy(veri["olay_turleri"][0]))
    with pytest.raises(ValueError, match="fed_faiz_indirimi"):
        olay_turu_satirlari(veri)


def test_bilinmeyen_kurum_kodu_hata_verir():
    veri = {
        "aktorler": [
            {"kod": "kisi1", "ad": "Kişi", "kategori": "kisi", "kurum_kod": "yok"},
        ]
    }
    with pytest.raises(ValueError, match="yok"):
        aktor_satirlari(veri)


@db_gerekli
def test_seed_ikinci_calistirmada_degisiklik_yok():
    beklenen_aktor = len(aktor_satirlari(yukle("aktorler")))
    conn = baglan()
    try:
        seed_et(conn)
        ikinci = seed_et(conn)

        assert ikinci.olay_turu_eklenen == 0
        assert ikinci.olay_turu_guncellenen == 0
        assert ikinci.olay_turu_pasiflestirilen == 0
        assert ikinci.aktor_eklenen == 0
        assert ikinci.aktor_guncellenen == 0
        assert ikinci.aktor_pasiflestirilen == 0

        with conn.cursor() as cur:
            cur.execute("SELECT count(*) FROM olay_turu WHERE aktif")
            assert cur.fetchone()[0] == 14
            cur.execute("SELECT count(*) FROM aktor")
            assert cur.fetchone()[0] == beklenen_aktor
            cur.execute(
                """
                SELECT count(*) FROM aktor a JOIN aktor k ON a.kurum_id = k.id
                WHERE a.kod = 'kevin_warsh' AND k.kod = 'fed'
                """
            )
            assert cur.fetchone()[0] == 1
    finally:
        conn.rollback()
        conn.close()
