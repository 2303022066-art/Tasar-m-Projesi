import re
import uuid
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import jsonschema
import psycopg
import pytest
import yaml
from app.ayarlar import Ayarlar
from app.main import app as uygulama
from app.rate_limit import KayanPencere, istemci_ip
from app.takvim import beklenen_son_is_gunu, guncel_degil
from starlette.requests import Request

from .conftest import istemci_olustur, vt_gerekli

TSI = ZoneInfo("Europe/Istanbul")
SOZLESME = yaml.safe_load((Path(__file__).resolve().parents[1] / "openapi.yaml").read_text("utf-8"))
HTTP_YONTEMLERI = {"get", "post", "put", "delete", "patch"}

# ---------------------------------------------------------------- şema doğrulama (OAS 3.0)


def _coz(oge):
    """$ref'leri açar ve OAS 3.0 `nullable` değerini JSON Schema'ya çevirir."""
    if isinstance(oge, list):
        return [_coz(x) for x in oge]
    if not isinstance(oge, dict):
        return oge
    if "$ref" in oge:
        hedef = SOZLESME
        for parca in oge["$ref"].lstrip("#/").split("/"):
            hedef = hedef[parca]
        return _coz(hedef)
    s = {k: _coz(v) for k, v in oge.items() if k not in ("example", "nullable")}
    if oge.get("nullable"):
        if "type" in s and isinstance(s["type"], str):
            s["type"] = [s["type"], "null"]
            if "enum" in s:
                s["enum"] = [*s["enum"], None]
        elif "type" not in s and "allOf" not in s:
            return {}  # türsüz nullable: her şeyi kabul eder
        else:
            return {"anyOf": [s, {"type": "null"}]}
    return s


FORMATLAR = jsonschema.FormatChecker(formats=())


@FORMATLAR.checks("date")
def _tarih(v):
    return (
        not isinstance(v, str)
        or bool(date.fromisoformat(v))
        and bool(re.fullmatch(r"\d{4}-\d\d-\d\d", v))
    )


@FORMATLAR.checks("date-time")
def _zaman(v):
    return not isinstance(v, str) or bool(
        re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(\.\d+)?Z", v)
    )


def dogrula(yanit, yol: str, yontem: str):
    """Durum kodu sözleşmede tanımlı mı ve gövde o durumun şemasına uyuyor mu."""
    tanim = SOZLESME["paths"][yol][yontem]["responses"]
    assert str(yanit.status_code) in tanim, f"{yol} {yontem}: {yanit.status_code} tanımsız"
    yanit_tanim = _coz(tanim[str(yanit.status_code)])
    if "content" not in yanit_tanim:
        assert yanit.content == b""
        return
    sema = yanit_tanim["content"]["application/json"]["schema"]
    jsonschema.Draft202012Validator(sema, format_checker=FORMATLAR).validate(yanit.json())
    if yanit.status_code == 429:
        assert int(yanit.headers["Retry-After"]) >= 1


def hata_mi(yanit, durum):
    assert yanit.status_code == durum
    govde = yanit.json()
    jsonschema.Draft202012Validator(_coz(SOZLESME["components"]["schemas"]["Hata"])).validate(govde)
    return govde


# ---------------------------------------------------------------- 1. sözleşme kapsamı


def test_sozlesme_yollari_ile_uygulama_ayni():
    beklenen = {
        (yol, y) for yol, op in SOZLESME["paths"].items() for y in op if y in HTTP_YONTEMLERI
    }
    uygulanan = {
        (yol, y)
        for yol, op in uygulama.openapi()["paths"].items()
        for y in op
        if y in HTTP_YONTEMLERI
    }
    # FastAPI yol parametre adları sözleşmeyle aynı ({id}, {token}) olmalı
    assert uygulanan == beklenen


# ---------------------------------------------------------------- 2. yanıt şemaları (gerçek veri)


@vt_gerekli
def test_health(client):
    r = client.get("/health")
    dogrula(r, "/health", "get")
    assert r.status_code == 200
    assert r.json()["durum"] == "ok" and r.json()["veritabani"] == "ok"


@vt_gerekli
@pytest.mark.parametrize("gun", [1, 30, 365])
def test_fiyat(client, gun):
    r = client.get("/fiyat", params={"gun": gun})
    dogrula(r, "/fiyat", "get")
    assert r.status_code == 200
    govde = r.json()
    assert len(govde["seri"]) == gun and govde["urun"] == "XAUTRY"
    tarihler = [n["tarih"] for n in govde["seri"]]
    assert tarihler == sorted(tarihler)
    son = govde["seri"][-1]
    assert son["gram_altin"] > 0 and son["ons_usd"] > 0
    assert son["usd_try"] == pytest.approx(son["gram_altin"] * 31.1035 / son["ons_usd"])


@vt_gerekli
def test_fiyat_varsayilan(client):
    r = client.get("/fiyat")
    dogrula(r, "/fiyat", "get")
    assert r.status_code == 200
    assert r.json()["gun"] == 30


@vt_gerekli
@pytest.mark.parametrize(
    "params",
    [
        {},
        {"limit": 5},
        {"yalnizca_onemli": "true"},
        {"aktor": "fed"},
        {"tur": "yok_boyle_tur"},
        {"dil": "tr"},
    ],
)
def test_haberler(client, params):
    r = client.get("/haberler", params=params)
    dogrula(r, "/haberler", "get")
    assert r.status_code == 200
    ogeler = r.json()["ogeler"]
    zamanlar = [o["yayin_zamani"] for o in ogeler]
    assert zamanlar == sorted(zamanlar, reverse=True)
    if params.get("yalnizca_onemli"):
        assert all(o["onemli"] for o in ogeler)
    if params.get("aktor"):
        assert all(o["aktor"]["kod"] == "fed" for o in ogeler)
    if params.get("dil"):
        assert all(o["dil"] == "tr" for o in ogeler)
    if params.get("tur"):
        assert ogeler == []
    if params.get("limit"):
        assert len(ogeler) <= params["limit"]


@vt_gerekli
def test_tahmin_guncel(client):
    r = client.get("/tahmin/guncel")
    dogrula(r, "/tahmin/guncel", "get")
    assert r.status_code == 200
    govde = r.json()
    assert govde["yasal_uyari"] == "Bu içerik yatırım tavsiyesi değildir."
    # 7. gerçek veri: h=1 ve h=5, saf modeli geçemedi
    assert sorted(t["ufuk_gun"] for t in govde["tahminler"]) == [1, 5]
    assert all(t["saf_modeli_gecti"] is False for t in govde["tahminler"])
    for t in govde["tahminler"]:
        p = t["yon_olasiligi"]
        assert t["yon"] == ("yukari" if p > 0.6 else "asagi" if p < 0.4 else "belirsiz")


@vt_gerekli
@pytest.mark.parametrize("ufuk", [1, 5])
def test_tahmin_isabet(client, ufuk):
    r = client.get("/tahmin/isabet", params={"ufuk": ufuk, "n": 10})
    dogrula(r, "/tahmin/isabet", "get")
    assert r.status_code == 200
    govde = r.json()
    assert govde["ufuk_gun"] == ufuk and govde["istenen"] == 10
    assert govde["degerlendirilen"] == len(govde["ogeler"])
    if govde["degerlendirilen"] == 0:
        assert govde["isabet_orani"] is None and govde["aralik_kapsama_orani"] is None


@vt_gerekli
def test_tahmin_isabet_varsayilan(client):
    r = client.get("/tahmin/isabet")
    dogrula(r, "/tahmin/isabet", "get")
    assert r.status_code == 200
    assert r.json()["istenen"] == 30 and r.json()["ufuk_gun"] == 1


@vt_gerekli
def test_olay_detay(client):
    with psycopg.connect(__import__("os").environ["DATABASE_URL"]) as c:
        (oid,) = c.execute(
            "SELECT id FROM olay WHERE motor_sonucu IS NOT NULL ORDER BY id DESC LIMIT 1"
        ).fetchone()
    r = client.get(f"/olaylar/{oid}")
    dogrula(r, "/olaylar/{id}", "get")
    assert r.status_code == 200
    govde = r.json()
    assert govde["id"] == oid and govde["yasal_uyari"]
    assert {m["ufuk_gun"] for m in govde["motor"]} == {1, 5}


@vt_gerekli
def test_olay_bulunamadi(client):
    r = client.get("/olaylar/999999999")
    dogrula(r, "/olaylar/{id}", "get")
    assert hata_mi(r, 404)["hata"]


@vt_gerekli
@pytest.mark.parametrize("gun", [1, 30, 180])
def test_takvim(client, gun):
    r = client.get("/takvim", params={"gun": gun})
    dogrula(r, "/takvim", "get")
    assert r.status_code == 200
    tarihler = [o["tarih"] for o in r.json()["ogeler"]]
    assert tarihler == sorted(tarihler)


# ---------------------------------------------------------------- 3. 422 gövdeleri


@vt_gerekli
@pytest.mark.parametrize(
    "yol,params,yol_sozlesme",
    [
        ("/fiyat", {"gun": 0}, "/fiyat"),
        ("/fiyat", {"gun": 366}, "/fiyat"),
        ("/fiyat", {"gun": "abc"}, "/fiyat"),
        ("/haberler", {"limit": 1000}, "/haberler"),
        ("/haberler", {"aktor": "x" * 49}, "/haberler"),
        ("/haberler", {"dil": "xx"}, "/haberler"),
        ("/tahmin/isabet", {"ufuk": 3}, "/tahmin/isabet"),
        ("/tahmin/isabet", {"n": 0}, "/tahmin/isabet"),
        ("/takvim", {"gun": 181}, "/takvim"),
        ("/olaylar/abc", {}, "/olaylar/{id}"),
        ("/olaylar/0", {}, "/olaylar/{id}"),
    ],
)
def test_422_hata_govdesi(client, yol, params, yol_sozlesme):
    r = client.get(yol, params=params)
    dogrula(r, yol_sozlesme, "get")
    govde = hata_mi(r, 422)
    assert isinstance(govde["ayrinti"], list)
    assert all({"alan", "mesaj"} <= set(a) for a in govde["ayrinti"])


@vt_gerekli
@pytest.mark.parametrize(
    "govde",
    [
        {"bildirim_belirteci": "kisa"},
        {"bildirim_belirteci": "x" * 30, "ekstra": 1},
        {"bildirim_belirteci": "x" * 30, "platform": "ios"},
        {},
    ],
)
def test_cihaz_422(client, govde):
    r = client.post("/devices", json=govde)
    dogrula(r, "/devices", "post")
    assert isinstance(hata_mi(r, 422)["ayrinti"], list)


def test_bilinmeyen_yol_hata_govdesi(client):
    hata_mi(client.get("/yok"), 404)


# ---------------------------------------------------------------- 4. cihaz


@vt_gerekli
def test_cihaz_yasam_dongusu(client):
    token = "test-" + uuid.uuid4().hex
    try:
        r1 = client.post("/devices", json={"bildirim_belirteci": token})
        dogrula(r1, "/devices", "post")
        assert r1.status_code == 201 and r1.json()["platform"] == "android"
        r2 = client.post("/devices", json={"bildirim_belirteci": token, "platform": "android"})
        dogrula(r2, "/devices", "post")
        assert r2.status_code == 200
        assert r2.json()["kayit_t"] == r1.json()["kayit_t"]
    finally:
        d1 = client.delete(f"/devices/{token}")
        d2 = client.delete(f"/devices/{token}")
    dogrula(d1, "/devices/{token}", "delete")
    dogrula(d2, "/devices/{token}", "delete")
    assert d1.status_code == 204 == d2.status_code
    assert client.delete("/devices/kisa").status_code == 204


# ---------------------------------------------------------------- 5. istek sınırı


def _ist(**kw):
    return Ayarlar(database_url=None, **kw)


def test_istek_siniri_61_istek_429():
    with istemci_olustur(_ist()) as c:
        kodlar = [c.get("/health").status_code for _ in range(60)]
        assert 429 not in kodlar
        r = c.get("/health")
        dogrula(r, "/fiyat", "get")  # 429 şeması: ortak IstekSiniri yanıtı
        assert hata_mi(r, 429)["hata"]
        assert int(r.headers["Retry-After"]) >= 1


def test_xff_guvenilmezse_yoksayilir():
    with istemci_olustur(_ist(trust_proxy=False), KayanPencere(limit=3)) as c:
        kodlar = [
            c.get("/health", headers={"X-Forwarded-For": f"9.9.9.{i}"}).status_code
            for i in range(4)
        ]
        assert kodlar[-1] == 429 and 429 not in kodlar[:3]


def test_xff_guvenilirse_son_girdi_sayilir():
    with istemci_olustur(_ist(trust_proxy=True), KayanPencere(limit=3)) as c:
        # İlk girdi sahte ve her istekte değişiyor: sayaç sıfırlanmamalı
        for i in range(3):
            r = c.get("/health", headers={"X-Forwarded-For": f"6.6.6.{i}, 1.2.3.4"})
            assert r.status_code != 429
        assert c.get("/health", headers={"X-Forwarded-For": "7.7.7.7, 1.2.3.4"}).status_code == 429
        # Farklı istemci (sağdaki girdi) ayrı sayılır
        assert c.get("/health", headers={"X-Forwarded-For": "6.6.6.0, 5.5.5.5"}).status_code != 429


def _istek(xff: str | None, host="10.0.0.1", cf: str | None = None) -> Request:
    basliklar = [(b"x-forwarded-for", xff.encode())] if xff is not None else []
    if cf is not None:
        basliklar.append((b"cf-connecting-ip", cf.encode()))
    return Request({"type": "http", "headers": basliklar, "client": (host, 1234)})


def test_istemci_ip_basligi_cloudflare():
    # Cloudflare arkasında: sağdaki XFF girdisi değişen çıkış IP'si; doğru kimlik CF başlığı
    ist = _istek("9.9.9.9, 172.64.0.1", cf="1.2.3.4")
    assert istemci_ip(ist, True, ip_basligi="cf-connecting-ip") == "1.2.3.4"
    # Başlık ayarı yoksa eski davranış (sağdaki XFF girdisi)
    assert istemci_ip(ist, True) == "172.64.0.1"
    # TRUST_PROXY kapalıyken başlık yok sayılır (doğrudan erişimde sahtelenebilir)
    assert istemci_ip(ist, False, ip_basligi="cf-connecting-ip") == "10.0.0.1"
    # Başlık eksikse XFF'e düşülür
    assert istemci_ip(_istek("6.6.6.6, 5.5.5.5"), True, ip_basligi="cf-connecting-ip") == "5.5.5.5"


def test_istemci_ip_birimi():
    assert istemci_ip(_istek("6.6.6.6, 1.2.3.4"), True) == "1.2.3.4"
    assert istemci_ip(_istek("6.6.6.6, 1.2.3.4"), False) == "10.0.0.1"
    assert istemci_ip(_istek("6.6.6.6, 1.2.3.4, "), True) == "1.2.3.4"
    assert istemci_ip(_istek("6.6.6.6, 1.2.3.4, 8.8.8.8"), True, hops=2) == "1.2.3.4"
    assert istemci_ip(_istek("1.2.3.4"), True, hops=2) == "10.0.0.1"  # yetersiz girdi
    assert istemci_ip(_istek(None), True) == "10.0.0.1"


def test_kayan_pencere_suresi_dolunca_serbest():
    t = [0.0]
    k = KayanPencere(limit=2, pencere_sn=60, saat=lambda: t[0])
    assert k.dene("a") is None and k.dene("a") is None
    assert k.dene("a") == 60
    t[0] = 61
    assert k.dene("a") is None


def test_cors_ve_https_basliklari():
    ayar = _ist(cors_origins=["https://ornek.test"], force_https=True)
    with istemci_olustur(ayar, KayanPencere(limit=1000)) as c:
        r = c.get("/health", headers={"Origin": "https://ornek.test"})
        assert r.headers["access-control-allow-origin"] == "https://ornek.test"
        assert "max-age" in r.headers["strict-transport-security"]
        r = c.get("/health", headers={"Origin": "https://kotu.test"})
        assert "access-control-allow-origin" not in r.headers
        r = c.get("/fiyat?gun=3", headers={"X-Forwarded-Proto": "http"}, follow_redirects=False)
        assert r.status_code == 308 and r.headers["location"].startswith("https://")
        assert r.headers["location"].endswith("/fiyat?gun=3")
        assert "strict-transport-security" in r.headers
        # /health yönlendirilmez: barındırıcının düz HTTP sağlık kontrolü 308 alırsa
        # servis sağlıksız sayılır (Render dağıtımları bu yüzden zaman aşımına düşüyordu).
        r = c.get("/health", headers={"X-Forwarded-Proto": "http"}, follow_redirects=False)
        assert r.status_code != 308
        assert "strict-transport-security" in r.headers
    with istemci_olustur(_ist(), KayanPencere(limit=1000)) as c:
        r = c.get("/health", headers={"X-Forwarded-Proto": "http", "Origin": "https://ornek.test"})
        assert r.status_code == 503  # yönlendirme/CORS/HSTS yok
        assert "strict-transport-security" not in r.headers
        assert "access-control-allow-origin" not in r.headers


def test_veritabani_yoksa_503_hata_govdesi():
    with istemci_olustur(_ist(), KayanPencere(limit=1000)) as c:
        r = c.get("/health")
        dogrula(r, "/health", "get")
        assert r.status_code == 503 and r.json()["veritabani"] == "hata"
        assert hata_mi(c.get("/fiyat"), 503)["hata"]


# ---------------------------------------------------------------- 6. bayatlık


def tsi(y, a, g, s, d=0):
    return datetime(y, a, g, s, d, tzinfo=TSI)


CUMA = date(2026, 12, 11)


@pytest.mark.parametrize(
    "simdi,beklenen",
    [
        (tsi(2026, 12, 14, 8), date(2026, 12, 11)),  # Pzt 08:00 -> D=Pazar
        (tsi(2026, 12, 14, 10), date(2026, 12, 11)),  # Pzt 10:00 -> D=Pzt
        (tsi(2026, 12, 15, 8), date(2026, 12, 11)),  # Sal 08:00 -> D=Pzt
        (tsi(2026, 12, 15, 10), date(2026, 12, 14)),  # Sal 10:00 -> D=Sal
        (tsi(2026, 12, 12, 12), date(2026, 12, 11)),  # Cumartesi
        (tsi(2026, 10, 30, 10), date(2026, 10, 28)),  # Cuma, Perşembe 29 Ekim tatil
        (tsi(2026, 11, 2, 10), date(2026, 10, 30)),
        (tsi(2026, 10, 30, 8), date(2026, 10, 28)),  # D=Perşembe(tatil) -> önceki iş günü Çarşamba
    ],
)
def test_beklenen_is_gunu(simdi, beklenen):
    assert beklenen_son_is_gunu(simdi) == beklenen


def test_bayatlik_hafta_sonu_kurallari():
    assert guncel_degil(CUMA, tsi(2026, 12, 14, 8)) is False
    assert guncel_degil(CUMA, tsi(2026, 12, 14, 10)) is False
    assert guncel_degil(CUMA, tsi(2026, 12, 15, 10)) is True
    assert guncel_degil(date(2026, 12, 14), tsi(2026, 12, 15, 10)) is False


def test_bayatlik_tatil_ve_bos_veri():
    assert guncel_degil(date(2026, 10, 28), tsi(2026, 10, 30, 10)) is False
    assert guncel_degil(date(2026, 10, 27), tsi(2026, 10, 30, 10)) is True
    assert guncel_degil(date(2026, 10, 30), tsi(2026, 11, 2, 10)) is False
    assert guncel_degil(None, tsi(2026, 11, 2, 10)) is True


def test_bayatlik_utc_zaman_tsi_ye_cevrilir():
    # 2026-12-14 05:00 UTC = 08:00 TSİ -> D=Pazar
    utc = datetime(2026, 12, 14, 5, 0, tzinfo=ZoneInfo("UTC"))
    assert beklenen_son_is_gunu(utc) == CUMA
    assert beklenen_son_is_gunu(utc + timedelta(hours=3)) == CUMA
