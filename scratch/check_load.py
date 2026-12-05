import json
from pathlib import Path

from league_ledger.db import connect
from league_ledger.espn.parse import parse_matchups, parse_teams
from league_ledger.load import save_matchups, save_raw_payload, save_teams

FIXTURES = Path(__file__).parent.parent / "tests" / "fixtures"

team_data = json.loads((FIXTURES / "2025_mTeam.json").read_text(encoding="utf-8"))
matchup_data = json.loads(
    (FIXTURES / "2025_mMatchupScore.json").read_text(encoding="utf-8")
)

with connect() as conn:
    save_raw_payload(conn, 2127, 2025, "mTeam", team_data)
    save_raw_payload(conn, 2127, 2025, "mMatchupScore", matchup_data)
    save_teams(conn, 2127, parse_teams(team_data))
    save_matchups(conn, 2127, parse_matchups(matchup_data))

    for table in ("raw_payloads", "teams", "matchups"):
        count = conn.execute(f"select count(*) from {table}").fetchone()[0]
        print(f"{table}: {count}")
