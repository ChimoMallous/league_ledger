import json
from pathlib import Path

import pytest

from league_ledger.espn.parse import (
    parse_matchups,
    parse_members,
    parse_teams,
    scrub_team_names,
)

TEAM_FIXTURE = Path(__file__).parent / "fixtures" / "2025_mTeam.json"
MATCHUP_FIXTURE = Path(__file__).parent / "fixtures" / "2025_mMatchupScore.json"


@pytest.fixture
def team_rows():
    data = json.loads(TEAM_FIXTURE.read_text(encoding="utf-8"))
    return parse_teams(data)


def test_parse_teams_returns_one_row_per_team(team_rows):
    assert len(team_rows) == 10


def test_parse_teams_team_1_values(team_rows):
    team1 = next(row for row in team_rows if row["team_id"] == 1)
    assert team1["wins"] == 10
    assert team1["losses"] == 5
    assert team1["final_rank"] == 3
    assert team1["points_for"] == 1638.48


@pytest.fixture
def matchup_rows():
    data = json.loads(MATCHUP_FIXTURE.read_text(encoding="utf-8"))
    return parse_matchups(data)


def test_parse_matchups_returns_one_row_per_game(matchup_rows):
    assert len(matchup_rows) == 85


def test_parse_matchups_week_1_values(matchup_rows):
    game1 = matchup_rows[0]
    assert game1["week"] == 1
    assert game1["home_team_id"] == 2
    assert game1["away_team_id"] == 9
    assert game1["home_score"] == 105.22
    assert game1["away_score"] == 108.48
    assert game1["playoff_tier"] == "NONE"
    assert game1["is_complete"] is True


def test_parse_matchups_flags_0_0_game_incomplete(matchup_rows):
    assert sum(1 for row in matchup_rows if not row["is_complete"]) == 1


def test_parse_matchups_skips_bye_week():
    data = {
        "seasonId": 2025,
        "schedule": [
            {
                "matchupPeriodId": 1,
                "home": {"teamId": 1, "totalPoints": 100.0},
                "playoffTierType": "NONE",
                "winner": "HOME",
            }
        ],
    }
    assert parse_matchups(data) == []


def test_parse_matchups_undecided_game_incomplete():
    data = {
        "seasonId": 2025,
        "schedule": [
            {
                "matchupPeriodId": 1,
                "home": {"teamId": 1, "totalPoints": 50.5},
                "away": {"teamId": 2, "totalPoints": 40.25},
                "playoffTierType": "NONE",
                "winner": "UNDECIDED",
            }
        ],
    }
    assert parse_matchups(data)[0]["is_complete"] is False


def test_parse_members_keeps_only_id_and_display_name():
    data = json.loads(TEAM_FIXTURE.read_text(encoding="utf-8"))

    rows = parse_members(data)

    # 11 accounts for 10 teams: one manager has a second, unused login.
    assert len(rows) == 11
    assert all(set(row) == {"member_id", "display_name"} for row in rows)
    assert all(row["member_id"].startswith("{") for row in rows)


def test_parse_members_drops_real_names():
    data = json.loads(TEAM_FIXTURE.read_text(encoding="utf-8"))
    assert "firstName" in data["members"][0]

    rows = parse_members(data)

    assert not any("firstName" in row or "lastName" in row for row in rows)


def test_scrub_team_names_replaces_name_and_abbrev():
    data = {"teams": [{"id": 7, "name": "Serial Trade Rapist", "abbrev": "STR"}]}

    scrubbed = scrub_team_names(data)

    assert scrubbed["teams"][0]["name"] == "Team 7"
    assert scrubbed["teams"][0]["abbrev"] == "T7"


def test_scrub_team_names_tolerates_a_view_without_teams():
    assert scrub_team_names({"seasonId": 2025}) == {"seasonId": 2025}
