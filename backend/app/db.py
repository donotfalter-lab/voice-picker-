from collections.abc import Iterator
from contextlib import contextmanager

import psycopg

from app.config import settings


@contextmanager
def get_conn() -> Iterator[psycopg.Connection]:
    """Open a connection; commits on success, rolls back on error, then closes."""
    with psycopg.connect(settings.database_url) as conn:
        yield conn
