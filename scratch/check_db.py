from league_ledger.db import connect

with connect() as conn:
    print(conn.execute("select 1").fetchone())
