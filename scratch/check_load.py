import json
from pathlib import Path

from league_ledger.db import connect
from league_ledger.load import save_raw_payload

FIXTURE = Path(__file__).parent.parent / "tests" / "fixtures" / "2025_mTeam.json"

data = json.loads(FIXTURE.read_text(encoding="utf-8"))

with connect() as conn:
    save_raw_payload(conn, 2127, 2025, "mTeam", data)
    count = conn.execute("select count(*) from raw_payloads").fetchone()
    print(f"rows in raw_payloads: {count[0]}")
