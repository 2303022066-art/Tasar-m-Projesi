from typing import Annotated, Literal

from fastapi import APIRouter, Query, Request

from app.db import havuz_al
from app.schemas import Haber, HaberListesi, aktor_ozet, tur_ozet, yanit

router = APIRouter(tags=["haber"])

SORGU = """
SELECT h.id, h.kaynak, h.baslik, h.ozet, h.url, h.dil, h.yayin_zamani, h.duygu_skoru,
       h.duygu_etiketi, h.olay_id, h.onemli,
       a.kod AS a_kod, a.ad AS a_ad, a.kategori AS a_kategori,
       t.kod AS t_kod, t.ad AS t_ad, t.ust_tur AS t_ust_tur, t.eylem_yonu AS t_eylem_yonu,
       o.etki_yorumu
FROM haber h
LEFT JOIN aktor a ON a.id = h.aktor_id
LEFT JOIN olay_turu t ON t.id = h.tur_id
LEFT JOIN olay o ON o.id = h.olay_id
WHERE (%(aktor)s::text IS NULL OR a.kod = %(aktor)s::text)
  AND (%(tur)s::text IS NULL OR t.kod = %(tur)s::text)
  AND (%(dil)s::text IS NULL OR h.dil = %(dil)s::text)
  AND (NOT %(onemli)s::boolean OR h.onemli)
ORDER BY h.yayin_zamani DESC, h.id DESC
LIMIT %(limit)s
"""


@router.get("/haberler")
async def haberleri_getir(
    request: Request,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    aktor: Annotated[str | None, Query(max_length=48)] = None,
    tur: Annotated[str | None, Query(max_length=48)] = None,
    yalnizca_onemli: bool = False,
    dil: Annotated[Literal["tr", "en"] | None, Query()] = None,
):
    async with havuz_al(request).connection() as conn:
        cur = await conn.execute(
            SORGU,
            {
                "aktor": aktor,
                "tur": tur,
                "onemli": yalnizca_onemli,
                "dil": dil,
                "limit": limit,
            },
        )
        satirlar = await cur.fetchall()
    ogeler = [
        Haber(
            id=s["id"],
            kaynak=s["kaynak"],
            baslik=s["baslik"],
            ozet=s["ozet"],
            url=s["url"],
            dil=s["dil"],
            yayin_zamani=s["yayin_zamani"],
            duygu_skoru=s["duygu_skoru"],
            duygu_etiketi=s["duygu_etiketi"],
            aktor=aktor_ozet(s),
            olay_turu=tur_ozet(s) if s["t_kod"] is not None else None,
            olay_id=s["olay_id"],
            etki_yorumu=s["etki_yorumu"],
            onemli=s["onemli"],
        )
        for s in satirlar
    ]
    return yanit(HaberListesi(ogeler=ogeler))
