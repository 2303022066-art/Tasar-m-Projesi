"""Ortam değişkenlerinden ayarlar. Gizli değer kodda tutulmaz."""

import os
from dataclasses import dataclass, field
from pathlib import Path


def _dotenv_yukle() -> None:
    """Yerel geliştirme kolaylığı: .env varsa, tanımlı olmayan değişkenleri doldurur."""
    for klasor in (Path(__file__).resolve().parents[1], Path(__file__).resolve().parents[2]):
        dosya = klasor / ".env"
        if not dosya.is_file():
            continue
        for satir in dosya.read_text(encoding="utf-8").splitlines():
            satir = satir.strip()
            if not satir or satir.startswith("#") or "=" not in satir:
                continue
            ad, _, deger = satir.partition("=")
            ad = ad.strip()
            deger = deger.strip()
            if len(deger) >= 2 and deger[0] == deger[-1] and deger[0] in "\"'":
                deger = deger[1:-1]
            os.environ.setdefault(ad, deger)


def _bool(ad: str) -> bool:
    return os.environ.get(ad, "").strip().lower() in {"1", "true", "yes", "evet"}


@dataclass(frozen=True)
class Ayarlar:
    database_url: str | None
    cors_origins: list[str] = field(default_factory=list)
    trust_proxy: bool = False
    trust_proxy_hops: int = 1
    force_https: bool = False
    # Önündeki vekilin üzerine yazdığı istemci IP başlığı (ör. Cloudflare: cf-connecting-ip).
    # Yalnızca TRUST_PROXY açıkken ve vekil bu başlığı her istekte kendisi koyuyorsa kullanılır.
    ip_basligi: str = ""

    @classmethod
    def ortamdan(cls) -> "Ayarlar":
        _dotenv_yukle()
        kaynaklar = os.environ.get("API_CORS_ORIGINS", "")
        try:
            hops = max(1, int(os.environ.get("TRUST_PROXY_HOPS", "1")))
        except ValueError:
            hops = 1
        return cls(
            database_url=os.environ.get("DATABASE_URL") or None,
            cors_origins=[o.strip() for o in kaynaklar.split(",") if o.strip()],
            trust_proxy=_bool("TRUST_PROXY"),
            trust_proxy_hops=hops,
            force_https=_bool("FORCE_HTTPS"),
            ip_basligi=os.environ.get("CLIENT_IP_HEADER", "").strip().lower(),
        )
