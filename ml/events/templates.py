"""Şablon tabanlı Türkçe etki yorumu ve bildirim metni (LLM KULLANILMAZ).

Şablonlar config/yorum_sablonlari.yaml içindedir; yasaklı kelime denetimi testlerde yapılır.
Bir şablonda tanımsız yer tutucu varsa KeyError fırlatılır (sessizce bozuk metin üretilmez).
"""

from __future__ import annotations

import math
from functools import cache
from typing import Any

from ml.common.ayarlar import yukle

UFUK_BILDIRIM = 1


@cache
def _tur_bilgisi() -> dict[str, dict[str, str]]:
    return {t["kod"]: t for t in yukle("olay_turleri")["olay_turleri"]}


def tur_adi(tur_kod: str) -> str:
    return _tur_bilgisi()[tur_kod]["ad"]


def ust_tur_adi(tur_kod: str) -> str:
    ust = _tur_bilgisi()[tur_kod]["ust_tur"]
    return yukle("olay_turleri")["ust_turler"][ust]["ad"]


def _ufuk(sonuc: dict, ufuk: int = UFUK_BILDIRIM) -> dict | None:
    for u in sonuc.get("ufuklar", []):
        if u["ufuk_gun"] == ufuk:
            return u
    return None


def yuzde_metni(log_getiri: float) -> str:
    """Log getiriyi '+%0,6' biçimine çevirir (Türkçe ondalık virgülü, işaretli, 1 basamak)."""
    yuzde = math.expm1(log_getiri) * 100
    isaret = "-" if round(yuzde, 1) < 0 else "+"
    return f"{isaret}%{abs(yuzde):.1f}".replace(".", ",")


def oran_metni(oran: float) -> str:
    """0.552 → '%55'."""
    return f"%{round(100 * oran)}"


def _doldur(sablon: str, degerler: dict[str, Any]) -> str:
    try:
        return sablon.format_map(degerler)
    except KeyError as e:
        raise KeyError(f"Şablonda tanımsız yer tutucu: {e}") from e


def etki_yorumu(tur_kod: str, sonuc: dict) -> str:
    """Motor sonucundan tarafsız etki yorumu (h=1 ufku esas alınır).

    sonuc["taban_orani"] varsa aynı oranın sıradan bir gündeki değeri de yazılır: "%55 yükseldi"
    tek başına bilgi gibi görünür, oysa gram altın zaten günlerin yaklaşık %55'inde yükselir.
    """
    s = yukle("yorum_sablonlari")
    sab = s["sablonlar"]
    u = _ufuk(sonuc)
    deg: dict[str, Any] = {
        "tur_adi": tur_adi(tur_kod),
        "ust_tur_adi": ust_tur_adi(tur_kod),
        "bildirim_uyari": s["bildirim_uyari"],
        "yasal_uyari": s["yasal_uyari"],
    }
    if u is None or not u.get("yeterli_veri"):
        return _doldur(sab["yetersiz_veri"], deg)
    deg["n"] = int(u["ornek_sayisi"])
    deg["k"] = round(u["yon_orani"] * u["ornek_sayisi"])
    deg["oran"] = oran_metni(u["yon_orani"])
    taban = sonuc.get("taban_orani")
    deg["taban_notu"] = (
        "" if taban is None else _doldur(sab["taban_notu"], {"taban": oran_metni(taban)})
    )
    deg["kanal"] = s["kanal_ifadeleri"][u.get("baskin_kanal") or "karma"]
    return _doldur(sab["ust_tur_kullanildi" if u.get("ust_tur_kullanildi") else "varsayilan"], deg)


def gelisme_metni(ulke: str) -> str:
    """Son dakika bildirimi: ne olduğunu söyler, yön iddia etmez (ml.events.son_dakika)."""
    s = yukle("yorum_sablonlari")
    deg = {"ulke": ulke, "bildirim_uyari": s["bildirim_uyari"]}
    return _doldur(s["sablonlar"]["bildirim_gelisme"], deg)


def bildirim_metni(tur_kod: str, sonuc: dict) -> str:
    """Olay bildirimi: 'Geçmiş n benzer olaydan k tanesinde ...' + zorunlu uyarı."""
    s = yukle("yorum_sablonlari")
    u = _ufuk(sonuc)
    if u is None or not u.get("yeterli_veri"):
        raise ValueError("Yetersiz veri: bildirim metni üretilemez")
    n = int(u["ornek_sayisi"])
    deg = {
        "tur_adi": tur_adi(tur_kod),
        "ust_tur_adi": ust_tur_adi(tur_kod),
        "n": n,
        "k": round(u["yon_orani"] * n),
        "tipik": yuzde_metni(u["tipik"]),
        "bildirim_uyari": s["bildirim_uyari"],
        "yasal_uyari": s["yasal_uyari"],
    }
    metin = _doldur(s["sablonlar"]["bildirim_olay"], deg)
    if not metin.rstrip().endswith(s["bildirim_uyari"]):
        raise ValueError("Bildirim metni zorunlu uyarı ile bitmiyor")
    return metin
