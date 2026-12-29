from collections.abc import Generator
from contextlib import contextmanager
from typing import Iterator

from psycopg import Connection
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from app.config import settings


def _normalize_dsn(url: str) -> str:
    # psycopg expects postgresql:// rather than SQLAlchemy's postgresql+psycopg://
    return url.replace("postgresql+psycopg://", "postgresql://", 1)


pool = ConnectionPool(
    conninfo=_normalize_dsn(settings.database_url),
    min_size=1,
    max_size=5,
    kwargs={"row_factory": dict_row},
    open=False,
)


def init_db() -> None:
    if pool.closed:
        pool.open()


def close_db() -> None:
    if not pool.closed:
        pool.close()


@contextmanager
def get_conn() -> Generator[Connection, None, None]:
    init_db()
    with pool.connection() as conn:
        yield conn