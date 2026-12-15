import os

import psycopg
from psycopg_pool import ConnectionPool

DATABASE_URL = os.environ.get(
    "DATABASE_URL", "postgresql://league:password@127.0.0.1:5432/league_ledger"
)

# open=False so importing this module never touches the network. The app opens the
# pool on startup; a hosted database is a TLS handshake away, so reusing connections
# across requests is the difference between a fast endpoint and a slow one.
pool = ConnectionPool(DATABASE_URL, min_size=1, max_size=10, open=False)


def connect() -> psycopg.Connection:
    """A standalone connection, for tests and scripts that manage their own transaction."""
    return psycopg.connect(DATABASE_URL, connect_timeout=5)
