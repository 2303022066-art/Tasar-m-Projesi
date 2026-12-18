"""FastAPI uygulaması: okuma ağırlıklı API (sözleşme: backend/openapi.yaml)."""

import logging
from collections.abc import Callable
from contextlib import asynccontextmanager
from datetime import datetime

import psycopg
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, RedirectResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.ayarlar import Ayarlar
from app.db import VeritabaniYok, havuz_olustur
from app.rate_limit import KayanPencere, istemci_ip
from app.routers import cihaz, fiyat, haber, olay, sistem, tahmin, takvim
from app.sabitler import SURUM

log = logging.getLogger("api")


def hata_yaniti(durum: int, hata: str, ayrinti=None, basliklar: dict | None = None):
    return JSONResponse({"hata": hata, "ayrinti": ayrinti}, status_code=durum, headers=basliklar)


def create_app(
    ayarlar: Ayarlar | None = None,
    limiter: KayanPencere | None = None,
    simdi: Callable[[], datetime] | None = None,
) -> FastAPI:
    ayarlar = ayarlar or Ayarlar.ortamdan()
    limiter = limiter or KayanPencere()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        havuz = havuz_olustur(ayarlar.database_url) if ayarlar.database_url else None
        if havuz is not None:
            # wait=False: veritabanı kapalıyken de açılır; /health 503 döner.
            await havuz.open(wait=False)
        app.state.havuz = havuz
        yield
        if havuz is not None:
            await havuz.close()

    app = FastAPI(title="Gram Altın AI API", version=SURUM, lifespan=lifespan)
    app.state.simdi = simdi
    app.state.limiter = limiter
    app.state.ayarlar = ayarlar

    # --- Hata gövdeleri: hepsi Hata şemasında ---
    @app.exception_handler(RequestValidationError)
    async def dogrulama_hatasi(request: Request, exc: RequestValidationError):
        ayrinti = [
            {
                "alan": ".".join(
                    str(p) for p in e["loc"] if p not in ("query", "path", "body", "header")
                ),
                "mesaj": e["msg"],
            }
            for e in exc.errors()
        ]
        return hata_yaniti(422, "geçersiz istek", ayrinti)

    @app.exception_handler(StarletteHTTPException)
    async def http_hatasi(request: Request, exc: StarletteHTTPException):
        return hata_yaniti(exc.status_code, str(exc.detail), None, getattr(exc, "headers", None))

    @app.exception_handler(psycopg.Error)
    @app.exception_handler(VeritabaniYok)
    async def veritabani_hatasi(request: Request, exc: Exception):
        log.error("veritabani hatasi: %s", type(exc).__name__)
        return hata_yaniti(503, "veritabanına ulaşılamıyor")

    @app.exception_handler(Exception)
    async def beklenmeyen(request: Request, exc: Exception):
        log.exception("beklenmeyen hata")
        return hata_yaniti(500, "sunucu hatası")

    # --- Ara katmanlar (sonradan eklenen dışta çalışır): CORS > HTTPS > istek sınırı ---
    @app.middleware("http")
    async def istek_siniri(request: Request, call_next):
        ip = istemci_ip(request, ayarlar.trust_proxy, ayarlar.trust_proxy_hops, ayarlar.ip_basligi)
        bekle = limiter.dene(ip)
        if bekle is not None:
            return hata_yaniti(429, "istek sınırı aşıldı", None, {"Retry-After": str(bekle)})
        return await call_next(request)

    if ayarlar.force_https:

        @app.middleware("http")
        async def https_zorla(request: Request, call_next):
            # /health muaf: barındırıcının iç sağlık kontrolü düz HTTP ile gelir; yönlendirme
            # alırsa servisi sağlıksız sayar (Render dağıtımı 15 dk sonra iptal ediyordu).
            if request.url.path != "/health" and (
                request.headers.get("x-forwarded-proto", "").lower() == "http"
            ):
                yanit = RedirectResponse(str(request.url.replace(scheme="https")), status_code=308)
            else:
                yanit = await call_next(request)
            yanit.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
            return yanit

    if ayarlar.cors_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=ayarlar.cors_origins,
            allow_methods=["GET", "POST", "DELETE"],
            allow_headers=["Content-Type"],
            expose_headers=["Retry-After"],
        )

    for r in (sistem, fiyat, haber, tahmin, olay, takvim, cihaz):
        app.include_router(r.router)
    return app


app = create_app()
