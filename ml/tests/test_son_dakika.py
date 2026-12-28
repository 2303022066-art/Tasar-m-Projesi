"""Son dakika kuralı: başlık süzgeci, eşik, yenilik şartı, durum dosyası, DB kaydı."""

from __future__ import annotations

import os
from datetime import UTC, datetime, timedelta

import pytest

from ml.events import son_dakika as sd
from ml.events.templates import gelisme_metni

SIMDI = datetime(2026, 12, 28, 8, 20, tzinfo=UTC)


@pytest.mark.parametrize(
    ("baslik", "beklenen"),
    [
        # 28.12.2026 gerçek başlıkları
        ("Trump says US military launched precision strike against Cuba", ["Küba"]),
        (
            "U.S. Military Strike Against Cuba Claimed as Explosions Are Reported in Havana",
            ["Küba"],
        ),
        ("Trump Orders Precision Strike On Cuban Military Sites", ["Küba"]),
        ("US strikes Cuba", ["Küba"]),
        ("Russia launches heavy missile attack on Ukraine hours before Christmas", ["Ukrayna"]),
        # olmamış saldırı
        ("Lawmakers warn Trump administration against preemptive strike on Cuba", []),
        ("US ramps up planning for possible strikes on Cuba", []),
        ("Oil prices slide after Trump rules out near-term strikes on Iran", []),
        ("Will Trump launch strikes on Iran?", []),
        # mecaz, afet, grev, anlaşma, siber, anma
        ("Trump attacks China over trade", []),
        ("Earthquake strikes Japan, tsunami alert issued", []),
        ("Rail strike in France enters third day", []),
        ("US strikes deal with India on tariffs", []),
        ("Cyber attack on Poland's grid", []),
        ("Ten years after US strikes on Libya", []),
        ("Fed holds rates steady", []),
    ],
)
def test_saldirilan_ulkeler(baslik, beklenen):
    assert sd.saldirilan_ulkeler(baslik) == beklenen


def _haberler(n: int, ulke: str = "Cuba", ayni: bool = False) -> sd.Sinyal:
    return sd.sinyal_topla(
        (
            f"site{i}.com",
            f"US launches strikes on {ulke}" + ("" if ayni else f" as day {i} begins"),
            f"https://site{i}.com/a",
        )
        for i in range(n)
    )


def _durum(s: sd.Sinyal, dk: int = 20) -> sd.Durum:
    return sd.Durum({sd._damga(SIMDI - timedelta(minutes=dk)): s})


def _gkg(site: str, baslik: str) -> str:
    s = [""] * 27
    s[3], s[4], s[26] = site, f"https://{site}/x", f"<PAGE_TITLE>{baslik}</PAGE_TITLE>"
    return "\t".join(s)


def test_esik_farkli_basligi_sayar_kopyayi_saymaz():
    n = sd.ayar()["en_az_farkli_baslik"]
    assert [g.ulke for g in sd.adaylar(_durum(_haberler(n)), SIMDI)] == ["Küba"]
    assert sd.adaylar(_durum(_haberler(n - 1)), SIMDI) == []
    assert sd.adaylar(_durum(_haberler(200, ayni=True)), SIMDI) == []  # tek ajans haberi


def test_site_adi_eki_farkli_baslik_sayilmaz():
    s = {str(i): [f"US strikes Cuba | Site {i}", ""] for i in range(50)}
    assert sd.Gelisme("Küba", s).farkli_baslik == 1


def test_pencere_disindaki_haber_sayilmaz():
    dk = sd.ayar()["pencere_saat"] * 60 + 1
    assert sd.adaylar(_durum(_haberler(50), dk), SIMDI) == []


def test_gecmis_zamanlari_pencereyle_cakismaz():
    z = sd.gecmis_zamanlari(SIMDI)
    a = sd.ayar()
    assert len(z) == a["gecmis_ornek"]
    assert max(z) < SIMDI - timedelta(hours=a["pencere_saat"])
    assert min(z) >= SIMDI - timedelta(hours=a["pencere_saat"] + a["gecmis_saat"] + 1)
    assert all(t.minute % 15 == 0 for t in z)


def test_yeni_gelisme_gecer_suren_savas_gecmez_ve_yeniden_okunmaz():
    durum = _durum(sd.birlestir([_haberler(40), _haberler(40, "Ukraine")]))
    eski = _gkg("a.com", "Russia launches missile attack on Ukraine")
    sayi = iter(range(1000))
    okunan = []

    def oku(t):
        okunan.append(t)
        return eski.replace("a.com", f"a{next(sayi)}.com")

    assert [g.ulke for g in sd.yeni_gelismeler(durum, SIMDI, oku)] == ["Küba"]
    assert "Ukrayna" in durum.eski_konu
    durum.eski_konu["Küba"] = sd._damga(SIMDI)
    okunan.clear()
    assert sd.yeni_gelismeler(durum, SIMDI, oku) == [] and okunan == []


def test_gecmis_okunamazsa_bildirim_yok_ve_karar_ertelenir():
    durum = _durum(_haberler(40))
    assert sd.yeni_gelismeler(durum, SIMDI, lambda t: None) == []
    assert durum.eski_konu == {}


def test_durum_dosyasi(tmp_path):
    yol = tmp_path / "alt" / "sd.json"
    assert sd.Durum.oku(yol).dosyalar == {}
    d = _durum(_haberler(3))
    d.dosyalar[sd._damga(SIMDI - timedelta(days=2))] = _haberler(1)
    d.yaz(yol, SIMDI)
    assert list(sd.Durum.oku(yol).dosyalar.values()) == [_haberler(3)]  # eski dosya atıldı
    yol.write_text("bozuk", encoding="utf-8")
    assert sd.Durum.oku(yol).dosyalar == {}


def test_yon_hesaplanamazsa_bildirim_yonsuz():
    m = gelisme_metni("Küba")
    assert m.startswith("Önemli gelişme (Küba):") and m.endswith("Yatırım tavsiyesi değildir.")
    assert not any(k in m.lower() for k in ("yüksel", "düş", "yukarı", "aşağı"))


@pytest.mark.skipif(not os.environ.get("DATABASE_URL"), reason="DATABASE_URL yok")
def test_kaydet_bir_kez_bildirir_ve_havuza_girmez(monkeypatch):
    from ml.common.db import baglan
    from ml.events import olay_isle as oi

    islenen = []
    monkeypatch.setattr(sd.saldiri, "piyasa_simdi", lambda an: None)
    monkeypatch.setattr(sd, "olay_isle", lambda c, i, k, **kw: islenen.append((i, kw["bildirim"])))
    g = sd.Gelisme("Küba", _haberler(30)["Küba"])
    an = datetime(2031, 3, 5, 8, 20, tzinfo=UTC)
    with baglan() as conn:
        try:
            with conn.cursor() as cur:
                cur.execute("SELECT count(*) FROM olay_turu WHERE kod = %s", (sd.TUR,))
                if cur.fetchone()[0] == 0:
                    pytest.skip("referans tabloları boş")
            assert sd.kaydet(conn, g, an, kuru=True) is True
            assert sd.kaydet(conn, g, an, kuru=True) is False
            assert len(islenen) == 1 and islenen[0][1] is False
            assert islenen[0][0] not in set(oi.katalog_oku(conn)["id"])
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT count(*), bool_and(onemli) FROM haber WHERE olay_id = %s",
                    (islenen[0][0],),
                )
                assert cur.fetchone() == (1, True)
        finally:
            conn.rollback()
