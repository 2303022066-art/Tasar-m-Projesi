from datetime import timedelta
from typing import Annotated

from fastapi import APIRouter, Query, Request

from app.db import havuz_al
from app.schemas import TakvimListesi, TakvimOgesi, aktor_ozet, yanit
from app.takvim import bugun_tsi

router = APIRouter(tags=["takvim"])

SORGU = """
SELECT k.id, k.tarih, k.zaman, k.tip, k.baslik, k.kaynak_url,
       a.kod AS a_kod, a.ad AS a_ad, a.kategori AS a_kategori
FROM takvim k
LEFT JOIN aktor a ON a.id = k.aktor_id
WHERE k.tarih BETWEEN %(bas)s AND %(son)s
ORDER BY k.tarih ASC, k.zaman ASC NULLS LAST, k.id ASC
"""


@router.get("/takvim")
async def takvim_getir(request: Request, gun: Annotated[int, Query(ge=1, le=180)] = 30):
    simdi = getattr(request.app.state, "simdi", None)
    bugun = bugun_tsi(simdi and simdi())
    async with havuz_al(request).connection() as conn:
        cur = await conn.execute(SORGU, {"bas": bugun, "son": bugun + timedelta(days=gun)})
        satirlar = await cur.fetchall()
    return yanit(
        TakvimListesi(
            ogeler=[
                TakvimOgesi(
                    id=s["id"],
                    tarih=s["tarih"],
                    zaman=s["zaman"],
                    tip=s["tip"],
                    baslik=s["baslik"],
                    aktor=aktor_ozet(s),
                    kaynak_url=s["kaynak_url"],
                )
                for s in satirlar
            ]
        )
    )
