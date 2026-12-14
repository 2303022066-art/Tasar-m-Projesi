from fastapi import APIRouter, Request, Response

from app.db import havuz_al
from app.schemas import Cihaz, CihazKayit, yanit

router = APIRouter(tags=["cihaz"])

UPSERT = """
INSERT INTO cihaz (bildirim_belirteci, platform) VALUES (%(token)s, %(platform)s)
ON CONFLICT (bildirim_belirteci) DO UPDATE SET son_gorulme_t = now()
RETURNING bildirim_belirteci, platform, kayit_t, (xmax = 0) AS yeni
"""


@router.post("/devices")
async def cihaz_kaydet(request: Request, govde: CihazKayit):
    async with havuz_al(request).connection() as conn:
        cur = await conn.execute(
            UPSERT, {"token": govde.bildirim_belirteci, "platform": govde.platform}
        )
        s = await cur.fetchone()
    return yanit(
        Cihaz(
            bildirim_belirteci=s["bildirim_belirteci"], platform=s["platform"], kayit_t=s["kayit_t"]
        ),
        201 if s["yeni"] else 200,
    )


# Not: yol parametresi bilerek doğrulanmaz; silme her zaman 204 (idempotent).
@router.delete("/devices/{token}", status_code=204)
async def cihaz_sil(request: Request, token: str):
    async with havuz_al(request).connection() as conn:
        await conn.execute("DELETE FROM cihaz WHERE bildirim_belirteci = %(t)s", {"t": token})
    return Response(status_code=204)
