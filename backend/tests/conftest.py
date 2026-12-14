"""Test setup: every test runs against a fresh copy of the sample warehouse.

- The app is pointed at TEST_DATABASE_URL (warehouse_test), never the real DB.
- warehouse_test is created automatically if it doesn't exist yet.
- Before EACH test, schema.sql + seed.sql are re-run, so tests can't affect
  each other: a test that picks stock doesn't leave less stock for the next.
"""
import os
from pathlib import Path

import psycopg
import pytest
from psycopg.conninfo import conninfo_to_dict, make_conninfo

TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL")
if not TEST_DATABASE_URL:
    raise RuntimeError("TEST_DATABASE_URL is not set (see .env.example).")

TEST_DB_NAME = conninfo_to_dict(TEST_DATABASE_URL)["dbname"]
if not TEST_DB_NAME.endswith("_test"):
    # Safety: the rebuild drops every table. Never let it hit real data.
    raise RuntimeError(f"Refusing to run tests against '{TEST_DB_NAME}': name must end in _test.")

# Must happen before the app is imported, so app.config reads the test URL.
os.environ["DATABASE_URL"] = TEST_DATABASE_URL

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402


def _find_sql_dir() -> Path:
    # Repo checkout (running on the host) or the /db mount (inside the api container).
    for candidate in (Path(__file__).resolve().parents[2] / "db", Path("/db")):
        if (candidate / "schema.sql").exists():
            return candidate
    raise RuntimeError("Can't find db/schema.sql")


SQL_DIR = _find_sql_dir()
REBUILD_SQL = (SQL_DIR / "schema.sql").read_text() + "\n" + (SQL_DIR / "seed.sql").read_text()


@pytest.fixture(scope="session", autouse=True)
def create_test_database():
    """Create warehouse_test once, if it isn't there yet."""
    # CREATE DATABASE can't run inside a transaction, hence autocommit, and
    # it has to be issued while connected to a different database ("postgres").
    admin_url = make_conninfo(TEST_DATABASE_URL, dbname="postgres")
    with psycopg.connect(admin_url, autocommit=True) as conn:
        exists = conn.execute(
            "SELECT 1 FROM pg_database WHERE datname = %s", (TEST_DB_NAME,)
        ).fetchone()
        if not exists:
            conn.execute(f'CREATE DATABASE "{TEST_DB_NAME}"')


@pytest.fixture(autouse=True)
def fresh_warehouse(create_test_database):
    """Rebuild warehouse_test from schema.sql + seed.sql before every test."""
    with psycopg.connect(TEST_DATABASE_URL) as conn:
        conn.execute(REBUILD_SQL)  # one transaction; commits when the block ends


@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture
def conn(fresh_warehouse):
    """A connection to the freshly rebuilt test warehouse, rows as dicts.

    For tests that call picking.py directly. Committed at the end of the
    test (harmless: the next test rebuilds everything anyway).
    """
    from psycopg.rows import dict_row

    with psycopg.connect(TEST_DATABASE_URL, row_factory=dict_row) as c:
        yield c
