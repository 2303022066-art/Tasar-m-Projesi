from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Query, Request

from app.db import havuz_al
from app.sabitler import ONS_GRAM_BOLENI, ONS_KODU, URUN_KODU
from app.schemas import FiyatNoktasi, FiyatYaniti, yanit
from app.takvim import guncel_degil

router = APIRouter(tags=["fiyat"])

SORGU = """
SELECT * FROM (
    SELECT f.tarih, f.kapanis, f.guncelleme_t, g.deger AS ons
    FROM gunluk_fiyat f
    JOIN urun u ON u.id = f.urun_id
    LEFT JOIN gosterge g ON g.kod = %(ons_kodu)s AND g.tarih = f.tarih
    WHERE u.kod = %(urun)s
    ORDER BY f.tarih DESC
    LIMIT %(gun)s
) s ORDER BY tarih ASC
"""


@router.get("/fiyat")
async def fiyat_getir(request: Request, gun: Annotated[int, Query(ge=1, le=365)] = 30):
    async with havuz_al(request).connection() as conn:
        cur = await conn.execute(SORGU, {"ons_kodu": ONS_KODU, "urun": URUN_KODU, "gun": gun})
        satirlar = await cur.fetchall()
    seri = [
        FiyatNoktasi(
            tarih=s["tarih"],
            gram_altin=s["kapanis"],
            ons_usd=s["ons"],
            usd_try=(s["kapanis"] * ONS_GRAM_BOLENI / s["ons"]) if s["ons"] else None,
        )
        for s in satirlar
    ]
    son: datetime | None = max((s["guncelleme_t"] for s in satirlar), default=None)
    simdi = getattr(request.app.state, "simdi", None)
    return yanit(
        FiyatYaniti(
            urun=URUN_KODU,
            gun=gun,
            son_guncelleme=son,
            guncel_degil=guncel_degil(
                satirlar[-1]["tarih"] if satirlar else None, simdi and simdi()
            ),
            seri=seri,
        )
    )
