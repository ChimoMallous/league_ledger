import os
import time

import psycopg
import pytest

from league_ledger.ai import ask as ask_module
from league_ledger.db import connect

LEAGUE_ID = 2127

# 15 requests per minute on the Gemini free tier for flash-lite, with headroom.
MIN_SECONDS_BETWEEN_CALLS = 4.2


@pytest.fixture(scope="session")
def league(request):
    """A read-only connection to a database that already has the league in it.

    Not the `db` fixture: evals score real answers about real data, so they need the
    synced league rather than a schema applied inside a rolled back transaction.
    """
    if not os.environ.get("GEMINI_API_KEY"):
        pytest.skip("GEMINI_API_KEY is not set")
    try:
        conn = connect()
    except psycopg.OperationalError:
        pytest.skip("Postgres is not running")

    games = conn.execute(
        "select count(*) from matchups where league_id = %s", (LEAGUE_ID,)
    ).fetchone()[0]
    if not games:
        conn.close()
        pytest.skip(f"League {LEAGUE_ID} is not synced into this database")

    yield conn
    conn.rollback()
    conn.close()


@pytest.fixture(autouse=True)
def throttle(monkeypatch):
    """Space out requests so a run does not trip the per-minute limit."""
    real = ask_module.generate
    last = 0.0

    def throttled(*args, **kwargs):
        nonlocal last
        wait = MIN_SECONDS_BETWEEN_CALLS - (time.monotonic() - last)
        if wait > 0:
            time.sleep(wait)
        last = time.monotonic()
        return real(*args, **kwargs)

    monkeypatch.setattr(ask_module, "generate", throttled)
