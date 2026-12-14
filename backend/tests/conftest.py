import asyncio
import os
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

BACKEND = Path(__file__).resolve().parents[1]
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from app.ayarlar import Ayarlar, _dotenv_yukle  # noqa: E402
from app.main import create_app  # noqa: E402
from app.rate_limit import KayanPencere  # noqa: E402

_dotenv_yukle()

VT_VAR = bool(os.environ.get("DATABASE_URL"))
vt_gerekli = pytest.mark.skipif(not VT_VAR, reason="DATABASE_URL tanımlı değil")


def istemci_olustur(ayarlar: Ayarlar, limiter: KayanPencere | None = None) -> TestClient:
    # psycopg async, Windows'ta ProactorEventLoop ile çalışmaz: Selector döngüsü kullan.
    return TestClient(
        create_app(ayarlar, limiter),
        backend_options={"loop_factory": asyncio.SelectorEventLoop},
    )


@pytest.fixture(scope="session")
def client():
    """Gerçek veritabanına bağlı istemci; istek sınırı testleri etkilenmesin diye geniş limitli."""
    ayarlar = Ayarlar.ortamdan()
    with istemci_olustur(ayarlar, KayanPencere(limit=100_000)) as c:
        yield c
