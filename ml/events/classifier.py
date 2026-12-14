"""Kural tabanlı haber sınıflandırıcı: metin → aktör ve olay türü.

Neden TF-IDF + lojistik regresyon YOK: katalogdaki başlıklar şablonla üretilmiştir
(ör. "<aktör> faiz indirdi"). Bu başlıklarla eğitilen bir model gerçek haber dilini
öğrenmez, yalnızca şablonu ezberler; ölçülen doğruluğu anlamsız olurdu. Bu yüzden
config/olay_turleri.yaml (anahtar ifadeler + hariç ifadeler) ve config/aktorler.yaml'daki
açık kurallar kullanılır. Kurallar tutucudur: emin olunamayan her durumda None döner,
yön ASLA tahmin edilmez (ör. birden çok tür eşleşirse None).
"""

from __future__ import annotations

import re
from functools import cache

from ml.common.ayarlar import yukle


def kucuk(metin: str) -> str:
    """Türkçe uyumlu küçük harf (İ→i, I→ı) ve tipografik kesme işaretlerinin düzeltilmesi."""
    metin = metin.replace("İ", "i").replace("I", "ı").lower()
    return metin.replace("’", "'").replace("‘", "'")


@cache
def _aktorler() -> dict[str, dict]:
    return {a["kod"]: a for a in yukle("aktorler")["aktorler"] if a.get("aktif", True)}


@cache
def _aktor_desenleri() -> list[tuple[str, re.Pattern[str], int]]:
    """(aktor_kod, desen, anahtar_uzunlugu) — kelime sınırlı, küçük harf duyarsız."""
    sonuc = []
    for kod, a in _aktorler().items():
        for kw in a["anahtar_kelimeler"]:
            k = kucuk(kw.strip())
            if not k:
                continue
            sonuc.append((kod, re.compile(rf"(?<!\w){re.escape(k)}(?!\w)"), len(k)))
    return sonuc


def aktor_bul(metin: str) -> str | None:
    """Metinde geçen aktif aktör (en uzun anahtar eşleşmesi kazanır); yoksa None."""
    m = kucuk(metin)
    en_iyi: tuple[int, str] | None = None
    for kod, desen, uzunluk in _aktor_desenleri():
        if desen.search(m) and (en_iyi is None or uzunluk > en_iyi[0]):
            en_iyi = (uzunluk, kod)
    return en_iyi[1] if en_iyi else None


def _liste(d: dict | list | None) -> list[str]:
    if not d:
        return []
    if isinstance(d, dict):
        return [kucuk(x) for dil in d.values() for x in (dil or [])]
    return [kucuk(x) for x in d]


@cache
def _turler() -> list[dict]:
    sonuc = []
    for t in yukle("olay_turleri")["olay_turleri"]:
        sonuc.append(
            {
                "kod": t["kod"],
                "anahtar": _liste(t["anahtar_kelimeler"]),
                "haric": _liste(t.get("haric_kelimeler")),
                "aktorler": set(t.get("ilgili_aktorler") or []),
            }
        )
    return sonuc


def _aktor_uygun(ilgili: set[str], aktor_kod: str | None) -> bool:
    """Boş liste = herhangi bir aktör. Kişi, bağlı olduğu kurum üzerinden de uygun sayılır."""
    if not ilgili:
        return True
    if aktor_kod is None:
        return False
    if aktor_kod in ilgili:
        return True
    kurum = (_aktorler().get(aktor_kod) or {}).get("kurum_kod")
    return kurum in ilgili


def olay_aktoru(tur_kod: str, aktor_kod: str | None) -> str | None:
    """Olayın aktörü: türün ilgili aktörü kişinin kurumuysa kurum kodu (katalogla tutarlılık)."""
    if aktor_kod is None:
        return None
    ilgili = next((t["aktorler"] for t in _turler() if t["kod"] == tur_kod), set())
    kurum = (_aktorler().get(aktor_kod) or {}).get("kurum_kod")
    if aktor_kod not in ilgili and kurum in ilgili:
        return kurum
    return aktor_kod


def tur_bul(metin: str, aktor_kod: str | None) -> str | None:
    """Olay türü kodu; eşleşme yok, hariç ifade var ya da belirsizse None."""
    m = kucuk(metin)
    adaylar = []
    for t in _turler():
        if not _aktor_uygun(t["aktorler"], aktor_kod):
            continue
        if any(h in m for h in t["haric"]):
            continue
        if any(a in m for a in t["anahtar"]):
            adaylar.append(t["kod"])
    return adaylar[0] if len(adaylar) == 1 else None
