"""Kural tabanlı sınıflandırıcı testleri (gerçekçi EN/TR başlıklar, olumsuz örnekler dahil)."""

from __future__ import annotations

import pytest

from ml.events.classifier import aktor_bul, olay_aktoru, tur_bul


def _sinifla(metin: str):
    a = aktor_bul(metin)
    return a, tur_bul(metin, a)


OLUMLU = [
    ("Fed cuts rates by 25 basis points", "fed", "fed_faiz_indirimi"),
    (
        "Federal Reserve lowers interest rates for the first time this year",
        "fed",
        "fed_faiz_indirimi",
    ),
    ("Federal Reserve raises interest rates by 25 basis points", "fed", "fed_faiz_artirimi"),
    ("FOMC holds rates steady, leaves rates unchanged", "fed", "fed_faiz_sabit"),
    ("TCMB politika faizini sabit bıraktı", "tcmb", "tcmb_faiz_sabit"),
    ("Merkez Bankası politika faizini düşürdü", "tcmb", "tcmb_faiz_indirimi"),
    ("TCMB faiz artırımına gitti", "tcmb", "tcmb_faiz_artirimi"),
    ("Turkish central bank cuts rates by 250 basis points", "tcmb", "tcmb_faiz_indirimi"),
    ("PBOC extends gold buying streak for another month", "pboc", "mb_altin_alimi"),
    ("TCMB altın rezervini artırdı", "tcmb", "mb_altin_alimi"),
]


@pytest.mark.parametrize(("metin", "aktor", "tur"), OLUMLU)
def test_olumlu(metin, aktor, tur):
    a, t = _sinifla(metin)
    assert a == aktor
    assert t == tur


OLUMSUZ = [
    "Fed may cut rates later this year",
    "Rate cut expectations rise after weak jobs data",
    "Fed could raise rates if inflation persists",
    "TCMB faiz indirimi yapabilir",
    "Markets await FOMC decision on Wednesday",
    "Gold prices rise as dollar slips",
    "Bank of England cuts rates by 25 basis points",  # pasif aktör
    "Altın fiyatları güne yükselişle başladı",
    "",
]


@pytest.mark.parametrize("metin", OLUMSUZ)
def test_olumsuz_tur_yok(metin):
    a = aktor_bul(metin)
    assert tur_bul(metin, a) is None


def test_aktor_olmadan_ilgili_aktorlu_tur_eslesmez():
    # Aktör belirtilmeyen "cuts rates" haberi Fed/TCMB türüne atanmaz
    assert tur_bul("Central bank cuts rates by 25 basis points", None) is None


def test_yanlis_aktor_eslesmez():
    assert tur_bul("Fed cuts rates by 25 basis points", "ecb") is None


def test_en_uzun_eslesme_kazanir():
    assert aktor_bul("Çin Merkez Bankası altın aldı") == "pboc"
    assert aktor_bul("Avrupa Merkez Bankası faizi açıkladı") == "ecb"
    assert aktor_bul("Merkez Bankası faizi açıkladı") == "tcmb"


def test_kelime_siniri_ve_buyuk_kucuk_harf():
    assert aktor_bul("the fed signals patience") == "fed"
    assert aktor_bul("The Federal Reserve said") == "fed"
    assert aktor_bul("Fedex shares jump") is None
    assert aktor_bul("tcmb duyurdu") == "tcmb"
    assert aktor_bul("IMF warns on growth") == "imf"
    assert aktor_bul("Pimfo news") is None
    # "fed" gündelik kelime: kısa karışık harfli anahtar harf duyarlı (GDELT GKG, 2026-12-19)
    assert aktor_bul("Doorbell camera catches fed-up FedEx driver") is None
    assert aktor_bul("Fed holds rates steady") == "fed"


def test_haric_ifadeler_yanlis_aktoru_eler():
    # 28.12.2026'da canlı listede görülen yanlış eşleşmeler
    for baslik in (
        "SEO Specialist Gets Fed Up With Generic Lead Generation Software",
        "'Just fight Ulberg!' Fed-up UFC fans react",
        "AI Is About to Rewrite History by Exposing the Lies We Were Fed",
        "Former Acting FBI Director Named ticklethewire.com Fed of the Year for 2026",
        "England and Wales Cricket Board (ECB) - The Official Website of the ECB",
        "REC LIMITED AVAILS ECB LOAN FACILITY OF USD 300 MILLION",
    ):
        assert aktor_bul(baslik) is None, baslik
    # hariç ifade geçse de gerçek anılma kaybolmaz
    assert aktor_bul("Fed-up investors sue Federal Reserve") == "fed"
    assert aktor_bul("Trump is fed up with the Fed") == "fed"
    assert aktor_bul("Fed's Warsh: rates up") == "kevin_warsh"
    assert aktor_bul("ECB raises rates") == "ecb"


def test_pasif_aktor_yok_sayilir():
    assert aktor_bul("Bank of Japan intervenes in currency market") is None


def test_kisi_kurum_uzerinden_uygun():
    metin = "Fed Chair Warsh: Fed cuts rates by 25 basis points"
    a = aktor_bul(metin)
    assert a == "kevin_warsh"
    assert tur_bul(metin, a) == "fed_faiz_indirimi"
    assert olay_aktoru("fed_faiz_indirimi", a) == "fed"


def test_belirsiz_birden_cok_tur_none():
    # Hem indirim hem artırım ifadesi: yön tahmin edilmez
    metin = "Fed cuts rates by 25 basis points while Fed raises interest rates on reserves"
    assert tur_bul(metin, "fed") is None


@pytest.mark.parametrize(
    ("baslik", "beklenen"),
    [
        # 21-26.12.2026'da yanlış olay açan gerçek başlıklar
        ("Keep some cash at home, ECB warns as cyberattacks on EU banks double", None),
        ("Oil Prices Fall as Trump Signals No Immediate Strikes on Iran", None),
        ("Oil prices slide after Trump rules out near-term strikes on Iran", None),
        ("Will the Stock Market Crash Under President Donald Trump in 2027?", None),
        ("Gold Tumbles After Trump Announces Strikes On Cuba", "jeopolitik_eylem"),
    ],
)
def test_ilgisiz_basliklar_olay_acmaz(baslik, beklenen):
    assert tur_bul(baslik, aktor_bul(baslik)) == beklenen
