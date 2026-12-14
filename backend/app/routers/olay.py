from typing import Annotated

from fastapi import APIRouter, HTTPException, Path, Request

from app.db import havuz_al
from app.routers.tahmin import benzer_listesi, motor_listesi
from app.sabitler import YASAL_UYARI
from app.schemas import OlayDetay, aktor_ozet, tur_ozet, yanit

router = APIRouter(tags=["olay"])

SORGU = """
SELECT o.id, o.tarih, o.olay_zamani, o.etkili_tarih, o.baslik, o.etki_yorumu, o.onay_durumu,
       o.kaynak, o.kaynak_url, o.motor_sonucu,
       a.kod AS a_kod, a.ad AS a_ad, a.kategori AS a_kategori,
       t.kod AS t_kod, t.ad AS t_ad, t.ust_tur AS t_ust_tur, t.eylem_yonu AS t_eylem_yonu
FROM olay o
JOIN olay_turu t ON t.id = o.tur_id
LEFT JOIN aktor a ON a.id = o.aktor_id
WHERE o.id = %(id)s
"""


@router.get("/olaylar/{id}")
async def olay_detay(request: Request, id: Annotated[int, Path(ge=1, le=2**63 - 1)]):
    async with havuz_al(request).connection() as conn:
        s = await (await conn.execute(SORGU, {"id": id})).fetchone()
    if s is None:
        raise HTTPException(status_code=404, detail="olay bulunamadı")
    motor = s["motor_sonucu"] if isinstance(s["motor_sonucu"], dict) else {}
    return yanit(
        OlayDetay(
            id=s["id"],
            tur=tur_ozet(s),
            aktor=aktor_ozet(s),
            tarih=s["tarih"],
            olay_zamani=s["olay_zamani"],
            etkili_tarih=s["etkili_tarih"],
            baslik=s["baslik"],
            etki_yorumu=s["etki_yorumu"],
            onay_durumu=s["onay_durumu"],
            kaynak=s["kaynak"],
            kaynak_url=s["kaynak_url"],
            motor=motor_listesi(motor.get("ufuklar")),
            benzer_olaylar=benzer_listesi(motor.get("benzer_olaylar")),
            yasal_uyari=YASAL_UYARI,
        )
    )
