from league_ledger.db import connect
from league_ledger.services.sync import sync_season

with connect() as conn:
    sync_season(conn, 2127, 2024)
    for table in ("teams", "matchups"):
        count = conn.execute(
            f"select count(*) from {table} where season = 2024"
        ).fetchone()[0]
        print(f"{table} in 2024: {count}")
