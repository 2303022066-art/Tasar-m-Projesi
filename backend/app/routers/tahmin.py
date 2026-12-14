from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import AfterValidator, TypeAdapter, ValidationError

from app.db import havuz_al
from app.sabitler import URUN_KODU, YASAL_UYARI, YON_ALT, YON_UST
from app.schemas import (
    BenzerOlay,
    GuncelTahmin,
    IsabetKarnesi,
    IsabetOgesi,
    KanalAciklama,
    MotorSonucu,
    OlayOzet,
    Tahmin,
    aktor_ozet,
    tur_ozet,
    yanit,
)
from app.takvim import guncel_degil

router = APIRouter(tags=["tahmin"])


def _ufuk(v: int) -> int:
    if v not in (1, 5):
        raise ValueError("Input should be 1 or 5")
    return v


_BENZER = TypeAdapter(list[BenzerOlay])


def motor_listesi(ufuklar) -> list[MotorSonucu]:
    """JSONB ufuklar listesini MotorSonucu'na eşler; bozuk öğeler atlanır."""
    sonuc = []
    for oge in ufuklar if isinstance(ufuklar, list) else []:
        try:
            sonuc.append(MotorSonucu.model_validate(oge))
        except ValidationError:
            continue
    return sonuc


def benzer_listesi(liste) -> list[BenzerOlay]:
    try:
        return _BENZER.validate_python(liste) if isinstance(liste, list) else []
    except ValidationError:
        return []


def yon_belirle(p: float) -> Literal["yukari", "asagi", "belirsiz"]:
    if p > YON_UST:
        return "yukari"
    if p < YON_ALT:
        return "asagi"
    return "belirsiz"


GUNCEL_SORGU = """
SELECT t.* FROM tahmin t
JOIN urun u ON u.id = t.urun_id
WHERE u.kod = %(urun)s
  AND t.tarih = (SELECT max(t2.tarih) FROM tahmin t2 WHERE t2.urun_id = t.urun_id)
ORDER BY t.ufuk_gun
"""

SON_OLAY_SORGU = """
SELECT o.id, o.tarih, o.baslik, o.etki_yorumu, o.motor_sonucu,
       a.kod AS a_kod, a.ad AS a_ad, a.kategori AS a_kategori,
       t.kod AS t_kod, t.ad AS t_ad, t.ust_tur AS t_ust_tur, t.eylem_yonu AS t_eylem_yonu
FROM olay o
JOIN olay_turu t ON t.id = o.tur_id
LEFT JOIN aktor a ON a.id = o.aktor_id
ORDER BY coalesce(o.olay_zamani, o.tarih::timestamptz) DESC, o.id DESC
LIMIT 1
"""


@router.get("/tahmin/guncel")
async def guncel_tahmin(request: Request):
    async with havuz_al(request).connection() as conn:
        satirlar = await (await conn.execute(GUNCEL_SORGU, {"urun": URUN_KODU})).fetchall()
        if not satirlar:
            raise HTTPException(status_code=404, detail="Henüz hiç tahmin üretilmedi")
        olay = await (await conn.execute(SON_OLAY_SORGU)).fetchone()
    tahminler = []
    for s in satirlar:
        kanal = s["kanal_aciklama"]
        try:
            kanal_m = KanalAciklama.model_validate(kanal) if kanal else None
        except ValidationError:
            kanal_m = None
        tahminler.append(
            Tahmin(
                id=s["id"],
                ufuk_gun=s["ufuk_gun"],
                tarih=s["tarih"],
                hedef_tarih=s["hedef_tarih"],
                yon=yon_belirle(s["yon_olasiligi"]),
                yon_olasiligi=s["yon_olasiligi"],
                alt_sinir=s["alt_sinir"],
                tipik_getiri=s["tipik_getiri"],
                ust_sinir=s["ust_sinir"],
                kanal_aciklama=kanal_m,
                ornek_sayisi=s["ornek_sayisi"],
                yukari_orani=s["yukari_orani"],
                benzer_olaylar=benzer_listesi(s["benzer_olaylar_json"]),
                model_surumu=s["model_surumu"],
                saf_modeli_gecti=s["saf_modeli_gecti"],
                veri_durumu=s["veri_durumu"],
            )
        )
    son_olay = None
    istatistik: list[MotorSonucu] = []
    if olay:
        son_olay = OlayOzet(
            id=olay["id"],
            tur=tur_ozet(olay),
            aktor=aktor_ozet(olay),
            tarih=olay["tarih"],
            baslik=olay["baslik"],
            etki_yorumu=olay["etki_yorumu"],
        )
        motor = olay["motor_sonucu"]
        istatistik = motor_listesi(motor.get("ufuklar") if isinstance(motor, dict) else None)
    simdi = getattr(request.app.state, "simdi", None)
    return yanit(
        GuncelTahmin(
            urun=URUN_KODU,
            son_guncelleme=max(s["olusturma_t"] for s in satirlar),
            guncel_degil=guncel_degil(satirlar[0]["tarih"], simdi and simdi()),
            yasal_uyari=YASAL_UYARI,
            tahminler=tahminler,
            son_olay=son_olay,
            son_olay_istatistigi=istatistik,
        )
    )


ISABET_SORGU = """
SELECT * FROM (
    SELECT t.tarih, t.hedef_tarih, t.ufuk_gun, t.yon_olasiligi, t.alt_sinir, t.ust_sinir,
           t.gerceklesen_getiri
    FROM tahmin t
    JOIN urun u ON u.id = t.urun_id
    WHERE u.kod = %(urun)s AND t.ufuk_gun = %(ufuk)s AND t.gerceklesen_getiri IS NOT NULL
    ORDER BY t.tarih DESC
    LIMIT %(n)s
) s ORDER BY tarih ASC
"""


@router.get("/tahmin/isabet")
async def isabet_karnesi(
    request: Request,
    n: Annotated[int, Query(ge=1, le=250)] = 30,
    ufuk: Annotated[int, AfterValidator(_ufuk)] = 1,
):
    async with havuz_al(request).connection() as conn:
        satirlar = await (
            await conn.execute(ISABET_SORGU, {"urun": URUN_KODU, "ufuk": ufuk, "n": n})
        ).fetchall()
    ogeler = []
    for s in satirlar:
        r = s["gerceklesen_getiri"]
        tahmin_yon = "yukari" if s["yon_olasiligi"] > 0.5 else "asagi"
        gercek_yon = "yukari" if r > 0 else "asagi"
        ogeler.append(
            IsabetOgesi(
                tarih=s["tarih"],
                hedef_tarih=s["hedef_tarih"],
                ufuk_gun=s["ufuk_gun"],
                yon_olasiligi=s["yon_olasiligi"],
                tahmin_yon=tahmin_yon,
                gerceklesen_getiri=r,
                gerceklesen_yon=gercek_yon,
                isabetli=tahmin_yon == gercek_yon,
                aralik_icinde=s["alt_sinir"] <= r <= s["ust_sinir"],
            )
        )
    toplam = len(ogeler)
    isabetli = sum(o.isabetli for o in ogeler)
    kapsama = sum(o.aralik_icinde for o in ogeler)
    return yanit(
        IsabetKarnesi(
            ufuk_gun=ufuk,
            istenen=n,
            degerlendirilen=toplam,
            isabetli=isabetli,
            isabet_orani=isabetli / toplam if toplam else None,
            aralik_kapsama_orani=kapsama / toplam if toplam else None,
            ogeler=ogeler,
        )
    )
