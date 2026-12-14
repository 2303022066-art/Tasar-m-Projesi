"""Bağlantı havuzu. Tüm sorgular parametrelidir; API yalnızca SELECT + cihaz yazımı yapar."""

from fastapi import Request
from psycopg import AsyncConnection
from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool

from app.sabitler import HAVUZ_MAX, HAVUZ_MIN, HAVUZ_TIMEOUT_SN, STATEMENT_TIMEOUT_MS


async def _yapilandir(conn: AsyncConnection) -> None:
    await conn.execute(f"SET statement_timeout = {int(STATEMENT_TIMEOUT_MS)}")


def havuz_olustur(database_url: str) -> AsyncConnectionPool:
    # timeout 30 sn: Neon soğuk başlangıcı için. open=False: lifespan'de açılır.
    return AsyncConnectionPool(
        database_url,
        min_size=HAVUZ_MIN,
        max_size=HAVUZ_MAX,
        timeout=HAVUZ_TIMEOUT_SN,
        configure=_yapilandir,
        kwargs={"autocommit": True, "row_factory": dict_row},
        open=False,
    )


class VeritabaniYok(Exception):
    pass


def havuz_al(request: Request) -> AsyncConnectionPool:
    havuz = getattr(request.app.state, "havuz", None)
    if havuz is None:
        raise VeritabaniYok("DATABASE_URL tanımlı değil")
    return havuz
