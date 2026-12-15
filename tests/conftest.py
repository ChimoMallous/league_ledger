import os
from pathlib import Path

import psycopg
import pytest

from league_ledger.db import connect

SCHEMA = Path(__file__).parent.parent / "sql" / "schema.sql"

TEST_LEAGUE_ID = 999_999


@pytest.fixture
def db():
    """A real Postgres connection whose changes are rolled back after each test."""
    try:
        conn = connect()
    except psycopg.OperationalError:
        if os.environ.get("CI"):
            raise
        pytest.skip("Postgres is not running")

    conn.execute(SCHEMA.read_text(encoding="utf-8"))
    yield conn
    conn.rollback()
    conn.close()
