import json
from pathlib import Path

from league_ledger.db import connect
from league_ledger.espn.parse import parse_teams
from league_ledger.load import save_raw_payload, save_teams

FIXTURE = Path(__file__).parent.parent / "tests" / "fixtures" / "2025_mTeam.json"

data = json.loads(FIXTURE.read_text(encoding="utf-8"))

with connect() as conn:
    save_raw_payload(conn, 2127, 2025, "mTeam", data)
    save_teams(conn, 2127, parse_teams(data))
    count_raw_payload = conn.execute("select count(*) from raw_payloads").fetchone()
    count_teams = conn.execute("select count(*) from teams").fetchone()
    print(
        f"rows in raw_payloads: {count_raw_payload[0]}\nrows in teams: {count_teams[0]}"
    )
