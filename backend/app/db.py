from collections.abc import Iterator
from contextlib import contextmanager

import psycopg
from psycopg.rows import dict_row

from app.config import settings


@contextmanager
def get_conn() -> Iterator[psycopg.Connection]:
    """Open one database connection for one piece of work.

    Usage:
        with get_conn() as conn:
            rows = conn.execute("SELECT ...").fetchall()

    - Rows come back as dicts ({"sku": "10001", ...}), not tuples.
    - Everything done inside the `with` block is one transaction:
      committed if the block finishes, rolled back if anything raises.
    - The connection is always closed at the end.
    """
    conn = psycopg.connect(settings.database_url, row_factory=dict_row)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
