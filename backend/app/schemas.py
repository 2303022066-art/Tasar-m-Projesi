"""openapi.yaml bileşen şemalarının Pydantic karşılıkları."""

from datetime import UTC, date, datetime
from typing import Annotated, Any, ClassVar, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, model_serializer


def _utc(v: datetime) -> datetime:
    if v.tzinfo is None:
        return v.replace(tzinfo=UTC)
    return v.astimezone(UTC)


UtcZaman = Annotated[datetime, AfterValidator(_utc)]


class Taban(BaseModel):
    """Sözleşmede zorunlu olmayan ve nullable olmayan alanlar None ise çıktıdan düşer."""

    model_config = ConfigDict(extra="ignore")
    opsiyonel: ClassVar[tuple[str, ...]] = ()

    @model_serializer(mode="wrap")
    def _cikti(self, handler) -> dict[str, Any]:
        veri = handler(self)
        for ad in self.opsiyonel:
            if veri.get(ad) is None:
                veri.pop(ad, None)
        return veri


class Hata(BaseModel):
    hata: str
    ayrinti: Any | None = None


class Saglik(BaseModel):
    durum: Literal["ok", "hata"]
    veritabani: Literal["ok", "hata"]
    zaman: UtcZaman
    surum: str


class FiyatNoktasi(BaseModel):
    tarih: date
    gram_altin: float | None
    ons_usd: float | None
    usd_try: float | None


class FiyatYaniti(BaseModel):
    urun: str
    gun: int
    son_guncelleme: UtcZaman | None
    guncel_degil: bool
    seri: list[FiyatNoktasi]


class AktorOzet(BaseModel):
    kod: str
    ad: str
    kategori: Literal["kurum", "kisi"]


class OlayTuruOzet(BaseModel):
    kod: str
    ad: str
    ust_tur: str
    eylem_yonu: str


class Haber(BaseModel):
    id: int
    kaynak: str
    baslik: str
    ozet: str | None
    url: str | None
    dil: str | None
    yayin_zamani: UtcZaman
    duygu_skoru: float | None
    duygu_etiketi: Literal["pozitif", "negatif", "notr"] | None
    aktor: AktorOzet | None
    olay_turu: OlayTuruOzet | None
    olay_id: int | None
    etki_yorumu: str | None
    onemli: bool


class HaberListesi(BaseModel):
    ogeler: list[Haber]


class KanalAciklama(Taban):
    opsiyonel = ("baskin_kanal",)
    pencere_gun: Literal[1, 5]
    ons_katkisi: float
    kur_katkisi: float
    toplam: float
    baskin_kanal: Literal["ons", "kur", "karma"] | None = None


class BenzerOlay(BaseModel):
    olay_id: int | None = None
    tarih: date
    baslik: str
    getiri_1g: float | None = None
    getiri_5g: float | None = None


class MotorSonucu(Taban):
    opsiyonel = ("ust_tur_kullanildi",)
    ufuk_gun: Literal[1, 5]
    yeterli_veri: bool
    kullanilan_tur: str | None = None
    ust_tur_kullanildi: bool | None = None
    ornek_sayisi: int = Field(ge=0)
    yon_orani: float | None = None
    tipik: float | None = None
    alt_sinir: float | None = None
    ust_sinir: float | None = None


class Tahmin(Taban):
    opsiyonel = ("id",)
    id: int | None = None
    ufuk_gun: Literal[1, 5]
    tarih: date
    hedef_tarih: date
    yon: Literal["yukari", "asagi", "belirsiz"]
    yon_olasiligi: float
    alt_sinir: float
    tipik_getiri: float
    ust_sinir: float
    kanal_aciklama: KanalAciklama | None
    ornek_sayisi: int | None
    yukari_orani: float | None
    benzer_olaylar: list[BenzerOlay]
    model_surumu: str
    saf_modeli_gecti: bool | None
    veri_durumu: dict[str, str] | None


class OlayOzet(BaseModel):
    id: int
    tur: OlayTuruOzet
    aktor: AktorOzet | None
    tarih: date
    baslik: str
    etki_yorumu: str | None


class GuncelTahmin(BaseModel):
    urun: str
    son_guncelleme: UtcZaman | None
    guncel_degil: bool
    yasal_uyari: str
    tahminler: list[Tahmin]
    son_olay: OlayOzet | None
    son_olay_istatistigi: list[MotorSonucu]


class IsabetOgesi(BaseModel):
    tarih: date
    hedef_tarih: date
    ufuk_gun: Literal[1, 5]
    yon_olasiligi: float
    tahmin_yon: Literal["yukari", "asagi"]
    gerceklesen_getiri: float
    gerceklesen_yon: Literal["yukari", "asagi"]
    isabetli: bool
    aralik_icinde: bool


class IsabetKarnesi(BaseModel):
    ufuk_gun: Literal[1, 5]
    istenen: int
    degerlendirilen: int
    isabetli: int
    isabet_orani: float | None
    aralik_kapsama_orani: float | None
    ogeler: list[IsabetOgesi]


class OlayDetay(BaseModel):
    id: int
    tur: OlayTuruOzet
    aktor: AktorOzet | None
    tarih: date
    olay_zamani: UtcZaman | None
    etkili_tarih: date
    baslik: str
    etki_yorumu: str | None
    onay_durumu: Literal["otomatik", "elle_onaylandi"]
    kaynak: str
    kaynak_url: str | None
    motor: list[MotorSonucu]
    benzer_olaylar: list[BenzerOlay]
    yasal_uyari: str


class TakvimOgesi(BaseModel):
    id: int
    tarih: date
    zaman: UtcZaman | None
    tip: Literal["toplanti", "veri_aciklamasi"]
    baslik: str
    aktor: AktorOzet | None
    kaynak_url: str | None


class TakvimListesi(BaseModel):
    ogeler: list[TakvimOgesi]


class CihazKayit(BaseModel):
    model_config = ConfigDict(extra="forbid")
    bildirim_belirteci: str = Field(min_length=20, max_length=4096)
    platform: Literal["android"] = "android"


class Cihaz(BaseModel):
    bildirim_belirteci: str
    platform: Literal["android"]
    kayit_t: UtcZaman


def yanit(model: BaseModel, durum: int = 200):
    """Modeli sözleşmeye uygun JSON gövdeyle döndürür (Z'li UTC zaman, null alanlar korunur)."""
    from fastapi.responses import JSONResponse

    return JSONResponse(model.model_dump(mode="json"), status_code=durum)


def aktor_ozet(satir: dict, on: str = "a_") -> AktorOzet | None:
    if satir.get(on + "kod") is None:
        return None
    return AktorOzet(kod=satir[on + "kod"], ad=satir[on + "ad"], kategori=satir[on + "kategori"])


def tur_ozet(satir: dict, on: str = "t_") -> OlayTuruOzet:
    return OlayTuruOzet(
        kod=satir[on + "kod"],
        ad=satir[on + "ad"],
        ust_tur=satir[on + "ust_tur"],
        eylem_yonu=satir[on + "eylem_yonu"],
    )
