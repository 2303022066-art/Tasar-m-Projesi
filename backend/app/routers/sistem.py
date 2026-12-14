from datetime import UTC, datetime

from fastapi import APIRouter, Request

from app.db import VeritabaniYok, havuz_al
from app.sabitler import SURUM
from app.schemas import Saglik, yanit

router = APIRouter(tags=["sistem"])


@router.get("/health")
async def saglik(request: Request):
    try:
        havuz = havuz_al(request)
        async with havuz.connection(timeout=5) as conn:
            await conn.execute("SELECT 1")
        db_durum = "ok"
    except (VeritabaniYok, Exception):
        db_durum = "hata"
    model = Saglik(
        durum="ok" if db_durum == "ok" else "hata",
        veritabani=db_durum,
        zaman=datetime.now(UTC),
        surum=SURUM,
    )
    return yanit(model, 200 if db_durum == "ok" else 503)
