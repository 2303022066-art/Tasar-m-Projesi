"""Şablon testleri: yasaklı kelime denetimi, uyarı varlığı, sayı biçimi."""

from __future__ import annotations

import math
import re

import pytest

from ml.common.ayarlar import yukle
from ml.events.templates import bildirim_metni, etki_yorumu, yuzde_metni

TURLER = [t["kod"] for t in yukle("olay_turleri")["olay_turleri"]]
YASAK = [re.compile(p) for p in yukle("yorum_sablonlari")["yasak_kalip_regex"]]
UYARI = yukle("yorum_sablonlari")["bildirim_uyari"]


def tr_kucuk(s: str) -> str:
    return s.replace("İ", "i").replace("I", "ı").lower()


def _u(h, yon_orani, ust=False, yeterli=True, kanal="ons", n=12, tipik=0.006):
    return {
        "ufuk_gun": h,
        "yeterli_veri": yeterli,
        "kullanilan_tur": "x",
        "ust_tur_kullanildi": ust,
        "ornek_sayisi": n if yeterli else 3,
        "yon_orani": yon_orani if yeterli else None,
        "tipik": tipik if yeterli else None,
        "alt_sinir": -0.01 if yeterli else None,
        "ust_sinir": 0.02 if yeterli else None,
        "baskin_kanal": kanal if yeterli else None,
    }


YONLER = {"yukari": 0.8, "asagi": 0.2, "belirsiz": 0.5}


def _sonuc(yon, ust=False, yeterli=True, kanal="ons"):
    return {"ufuklar": [_u(1, YONLER[yon], ust, yeterli, kanal), _u(5, 0.5, ust, yeterli)]}


def _hepsi():
    for tur in TURLER:
        for yon in YONLER:
            for ust in (False, True):
                for kanal in ("ons", "kur", "karma", None):
                    yield tur, _sonuc(yon, ust=ust, kanal=kanal)
        yield tur, _sonuc("belirsiz", yeterli=False)


def test_yasak_kelime_yok():
    sayac = 0
    for tur, sonuc in _hepsi():
        metinler = [etki_yorumu(tur, sonuc)]
        if sonuc["ufuklar"][0]["yeterli_veri"]:
            metinler.append(bildirim_metni(tur, sonuc))
        for m in metinler:
            kucuk = tr_kucuk(m)
            for rx in YASAK:
                assert not rx.search(kucuk), f"{tur}: yasak kalıp {rx.pattern!r} → {m}"
            sayac += 1
    assert sayac > 100


def test_turkce_kucuk_harf():
    assert tr_kucuk("İSTANBUL Iğdır") == "istanbul ığdır"


def test_bildirimde_uyari_var():
    m = bildirim_metni("fed_faiz_indirimi", _sonuc("yukari"))
    assert m.endswith(UYARI)
    assert "12" in m and "10" in m  # n=12, k=round(0,8*12)=10


def test_yorum_sayi_ve_taban_oran_yazar():
    s = {**_sonuc("yukari"), "taban_orani": 0.549}
    m = etki_yorumu("fed_faiz_artirimi", s)
    assert "12 benzer olaydan 10 tanesinde" in m and "(%80)" in m
    assert "Herhangi bir günde bu oran %55." in m
    assert "yön:" not in m  # zayıf oran kesin yön gibi gösterilmez
    assert "Herhangi" not in etki_yorumu("fed_faiz_artirimi", _sonuc("yukari"))


def test_kanal_ifadeleri():
    s = yukle("yorum_sablonlari")
    assert s["kanal_ifadeleri"]["karma"] in etki_yorumu(
        "fed_faiz_sabit", _sonuc("yukari", kanal=None)
    )
    assert s["kanal_ifadeleri"]["kur"] in etki_yorumu(
        "fed_faiz_sabit", _sonuc("yukari", kanal="kur")
    )


def test_yetersiz_ve_ust_tur():
    y = etki_yorumu("fed_faiz_indirimi", _sonuc("yukari", yeterli=False))
    assert "yön değerlendirmesi yapılmamıştır" in y and "yön:" not in y
    ust = etki_yorumu("fed_faiz_indirimi", _sonuc("yukari", ust=True))
    assert "Parasal Gevşeme" in ust
    with pytest.raises(ValueError):
        bildirim_metni("fed_faiz_indirimi", _sonuc("yukari", yeterli=False))


def test_sayi_bicimi():
    assert yuzde_metni(math.log(1.006)) == "+%0,6"
    assert yuzde_metni(math.log(0.992)) == "-%0,8"
    assert yuzde_metni(0.0) == "+%0,0"
    assert "+%0,6" in bildirim_metni("fed_faiz_indirimi", _sonuc("yukari"))


def test_eksik_yer_tutucu_hata_verir(monkeypatch):
    from ml.events import templates

    gercek = templates.yukle

    def sahte(ad):
        d = dict(gercek(ad))
        if ad == "yorum_sablonlari":
            d = {**d, "sablonlar": {**d["sablonlar"], "varsayilan": "{yok_boyle_bir_sey}"}}
        return d

    monkeypatch.setattr(templates, "yukle", sahte)
    with pytest.raises(KeyError):
        etki_yorumu("fed_faiz_sabit", _sonuc("yukari"))
