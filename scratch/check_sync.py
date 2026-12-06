from league_ledger.db import connect
from league_ledger.services.sync import sync_league

with connect() as conn:
    print(sync_league(conn, 2127, 2026))
    for table in ("raw_payloads", "teams", "matchups"):
        count = conn.execute(f"select count(*) from {table}").fetchone()[0]
        print(f"{table}: {count}")
