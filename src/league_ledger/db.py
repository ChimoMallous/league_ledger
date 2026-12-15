import os

import psycopg

DATABASE_URL = os.environ.get(
    "DATABASE_URL", "postgresql://league:password@127.0.0.1:5432/league_ledger"
)


def connect() -> psycopg.Connection:
    return psycopg.connect(DATABASE_URL, connect_timeout=5)
