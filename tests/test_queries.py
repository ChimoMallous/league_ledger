import json
from pathlib import Path

from conftest import TEST_LEAGUE_ID

from league_ledger.espn.parse import parse_teams
from league_ledger.load import save_teams
from league_ledger.queries.standings import get_standings

TEAM_FIXTURE = Path(__file__).parent / "fixtures" / "2025_mTeam.json"


def team(team_id, wins, points_for, final_rank=0):
    return {
        "season": 2026,
        "team_id": team_id,
        "member_id": f"member-{team_id}",
        "name": f"Team {team_id}",
        "wins": wins,
        "losses": 13 - wins,
        "ties": 0,
        "final_rank": final_rank,
        "points_for": points_for,
        "points_against": 1000.0,
    }


def test_standings_finished_season_sorted_by_final_rank(db):
    data = json.loads(TEAM_FIXTURE.read_text(encoding="utf-8"))
    save_teams(db, TEST_LEAGUE_ID, parse_teams(data))

    rows = get_standings(db, TEST_LEAGUE_ID, 2025)

    assert len(rows) == 10
    assert [row["final_rank"] for row in rows] == list(range(1, 11))
    team1 = next(row for row in rows if row["team_id"] == 1)
    assert team1["final_rank"] == 3
    assert float(team1["points_for"]) == 1638.48
    assert "member_id" not in team1


def test_standings_in_progress_season_sorted_by_wins_then_points(db):
    save_teams(
        db,
        TEST_LEAGUE_ID,
        [
            team(1, wins=8, points_for=1200.0),
            team(2, wins=10, points_for=1100.0),
            team(3, wins=8, points_for=1300.0),
        ],
    )

    rows = get_standings(db, TEST_LEAGUE_ID, 2026)

    assert [row["team_id"] for row in rows] == [2, 3, 1]


def test_standings_unknown_season_returns_empty_list(db):
    assert get_standings(db, TEST_LEAGUE_ID, 1999) == []
