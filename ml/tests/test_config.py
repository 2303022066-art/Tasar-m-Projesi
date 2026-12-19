"""Yapılandırma dosyalarının (config/*.yaml) tutarlılık testleri."""

import re
from pathlib import Path

import pytest
import yaml

CONFIG_DIR = Path(__file__).resolve().parents[2] / "config"
DOSYALAR = ["olay_turleri", "aktorler", "yorum_sablonlari", "esikler", "gostergeler"]

BEKLENEN_TURLER = {
    "fed_faiz_indirimi": "parasal_gevseme",
    "fed_faiz_artirimi": "parasal_sikilasma",
    "fed_faiz_sabit": "para_politikasi_sabit",
    "tcmb_faiz_indirimi": "parasal_gevseme",
    "tcmb_faiz_artirimi": "parasal_sikilasma",
    "tcmb_faiz_sabit": "para_politikasi_sabit",
    "mb_altin_alimi": "altin_talebi",
    "jeopolitik_tehdit": "risk_istahi_azalma",
    "jeopolitik_eylem": "risk_istahi_azalma",
    "abd_makro_beklenti_alti": "abd_makro",
    "abd_makro_beklenti_ustu": "abd_makro",
    "ticaret_tarife_gerilimi": "risk_istahi_azalma",
    "finansal_stres": "risk_istahi_azalma",
    "etkili_kisi_risk_uyarisi": "risk_istahi_azalma",
}

BEKLENEN_GOSTERGELER = {
    "ONS_USD",
    "USDTRY",
    "EURTRY",
    "DXY",
    "VIX",
    "SP500",
    "PETROL_WTI",
    "XLF",
    "DGS10",
    "DFF",
    "T10YIE",
    "DGS2",
    "GPRD",
    "GPRD_THREAT",
    "GPRD_ACT",
    "HABER_DUYGU",
    "USDTRY_YF",
    "KULCE_ALTIN_AYLIK",
}


def yukle(ad):
    with open(CONFIG_DIR / f"{ad}.yaml", encoding="utf-8") as f:
        return yaml.safe_load(f)


def tr_kucuk(metin):
    return metin.replace("İ", "i").replace("I", "ı").lower()


def metinler(nesne):
    if isinstance(nesne, str):
        yield nesne
    elif isinstance(nesne, dict):
        for v in nesne.values():
            yield from metinler(v)
    elif isinstance(nesne, (list, tuple)):
        for v in nesne:
            yield from metinler(v)


@pytest.mark.parametrize("ad", DOSYALAR)
def test_yaml_okunur(ad):
    assert isinstance(yukle(ad), dict)


def test_olay_turleri_tam_ve_esleme():
    turler = yukle("olay_turleri")["olay_turleri"]
    assert len(turler) == 14
    kodlar = [t["kod"] for t in turler]
    assert len(set(kodlar)) == 14
    assert {t["kod"]: t["ust_tur"] for t in turler} == BEKLENEN_TURLER


def test_olay_turleri_alanlar():
    izinli = {
        "gevseme",
        "sikilasma",
        "sabit",
        "altin_alimi",
        "tehdit",
        "eylem",
        "negatif_surpriz",
        "pozitif_surpriz",
        "gerilim",
        "stres",
        "uyari",
    }
    for t in yukle("olay_turleri")["olay_turleri"]:
        assert t["eylem_yonu"] in izinli, t["kod"]
        assert t["aciklama"] and t["ad"]
        for blok in ("anahtar_kelimeler", "haric_kelimeler"):
            assert set(t[blok]) == {"tr", "en"}, (t["kod"], blok)
            assert t[blok]["tr"] and t[blok]["en"], (t["kod"], blok)
        assert isinstance(t["ilgili_aktorler"], list)


def test_ust_turler_tanimli():
    veri = yukle("olay_turleri")
    kullanilan = {t["ust_tur"] for t in veri["olay_turleri"]}
    tanimli = set(veri["ust_turler"])
    birlestirme = set(yukle("esikler")["ust_tur_birlestirme"])
    assert kullanilan <= tanimli
    assert kullanilan <= birlestirme
    for ad, v in veri["ust_turler"].items():
        assert v["ad"] and v["aciklama"], ad


def test_abd_makro_birlestirme_kapali():
    assert yukle("esikler")["ust_tur_birlestirme"]["abd_makro"] is False


def test_aktor_kodlari():
    aktorler = yukle("aktorler")["aktorler"]
    kodlar = [a["kod"] for a in aktorler]
    assert len(kodlar) == len(set(kodlar))
    for a in aktorler:
        assert a["kategori"] in ("kurum", "kisi")
        assert isinstance(a["aktif"], bool)
        assert a["anahtar_kelimeler"]
        if a["kategori"] == "kisi":
            assert a["unvan"]
            if a["aktif"]:
                assert a["kaynak_url"].startswith("http")
                assert str(a["dogrulama_tarihi"]) == "2026-12-14"
            if a["kurum_kod"] is not None:
                assert a["kurum_kod"] in kodlar
    for t in yukle("olay_turleri")["olay_turleri"]:
        for k in t["ilgili_aktorler"]:
            assert k in kodlar, (t["kod"], k)


def test_sablonlarda_yasakli_ifade_yok():
    s = yukle("yorum_sablonlari")
    kelimeler = [tr_kucuk(k) for k in s["yasak_kelimeler"]]
    regexler = [re.compile(r, re.IGNORECASE) for r in s["yasak_kalip_regex"]]
    kelime_regex = [re.compile(r"(?<!\w)" + re.escape(k) + r"(?!\w)") for k in kelimeler]
    assert s["sablonlar"] and s["tur_ozel"]
    for metin in list(metinler(s["sablonlar"])) + list(metinler(s["tur_ozel"])):
        kucuk = tr_kucuk(metin)
        for r in kelime_regex + regexler:
            assert not r.search(kucuk), (metin, r.pattern)


def test_yasak_regex_yanlis_pozitif_vermez():
    s = yukle("yorum_sablonlari")
    regexler = [re.compile(r, re.IGNORECASE) for r in s["yasak_kalip_regex"]]
    for temiz in [
        "alt sınır",
        "alan veri",
        "sabit bıraktı",
        "gram altını",
        "satış verisi",
        "yatırım tavsiyesi değildir",
    ]:
        assert not any(r.search(tr_kucuk(temiz)) for r in regexler), temiz
    for kotu in [
        "hemen al",
        "satın alın",
        "fırsatı kaçırmayın",
        "kesin kazandırır",
        "tavsiye ederiz",
    ]:
        assert any(r.search(tr_kucuk(kotu)) for r in regexler), kotu


def test_uyari_metinleri():
    s = yukle("yorum_sablonlari")
    assert s["yasal_uyari"] == "Bu içerik yatırım tavsiyesi değildir."
    assert s["bildirim_uyari"] == "Yatırım tavsiyesi değildir."


def test_sablon_yer_tutucular_tanimli():
    s = yukle("yorum_sablonlari")
    tanimli = set(s["degiskenler"])
    for metin in list(metinler(s["sablonlar"])) + list(metinler(s["tur_ozel"])):
        for ad in re.findall(r"\{(\w+)\}", metin):
            assert ad in tanimli, (metin, ad)
    assert set(s["yon_ifadeleri"]) == {"yukari", "asagi", "belirsiz"}
    assert set(s["kanal_ifadeleri"]) == {"ons", "kur", "karma"}
    assert {
        "varsayilan",
        "ust_tur_kullanildi",
        "yetersiz_veri",
        "bildirim_olay",
        "bildirim_tahmin",
    } <= set(s["sablonlar"])
    assert len(s["tur_ozel"]) >= 3
    kodlar = set(BEKLENEN_TURLER)
    assert set(s["tur_ozel"]) <= kodlar


def test_esik_degerleri():
    e = yukle("esikler")
    assert e["kesme"] == {"saat": "06:00", "saat_dilimi": "Europe/Istanbul"}
    # 2026-12-19: ekip kararıyla gerçek gönderim açıldı (Faz 5); yine de tür bool olmalı.
    assert isinstance(e["bildirim"]["kuru_calistirma"], bool)
    assert e["olay_motoru"]["ufuklar"] == [1, 5]
    assert e["tutarlilik"]["gram_ons_kur_bolen"] == 31.1035


def test_gostergeler():
    g = yukle("gostergeler")
    kodlar = [x["kod"] for x in g["gostergeler"]]
    assert len(kodlar) >= 12
    assert len(kodlar) == len(set(kodlar))
    assert set(kodlar) == BEKLENEN_GOSTERGELER
    for x in g["gostergeler"]:
        assert x["kaynak"] in {"yfinance", "evds", "fred", "gpr", "turetilmis"}
        assert isinstance(x["ek_gecikme_is_gunu"], int)
    assert [u["kod"] for u in g["urunler"]] == ["XAUTRY"]
