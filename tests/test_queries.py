import json
from pathlib import Path

from conftest import TEST_LEAGUE_ID

from league_ledger.espn.parse import parse_matchups, parse_teams
from league_ledger.load import save_matchups, save_teams
from league_ledger.queries.champions import get_champions
from league_ledger.queries.matchups import get_matchups
from league_ledger.queries.records import get_records
from league_ledger.queries.standings import get_standings

FIXTURES = Path(__file__).parent / "fixtures"
TEAM_FIXTURE = FIXTURES / "2025_mTeam.json"
MATCHUP_FIXTURE = FIXTURES / "2025_mMatchupScore.json"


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
    assert team1["points_for"] == 1638.48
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


def load_2025(db):
    teams = json.loads(TEAM_FIXTURE.read_text(encoding="utf-8"))
    matchups = json.loads(MATCHUP_FIXTURE.read_text(encoding="utf-8"))
    save_teams(db, TEST_LEAGUE_ID, parse_teams(teams))
    save_matchups(db, TEST_LEAGUE_ID, parse_matchups(matchups))


def test_matchups_whole_season(db):
    load_2025(db)

    rows = get_matchups(db, TEST_LEAGUE_ID, 2025)

    assert len(rows) == 85
    assert [row["week"] for row in rows] == sorted(row["week"] for row in rows)


def test_matchups_one_week_with_team_names(db):
    load_2025(db)

    rows = get_matchups(db, TEST_LEAGUE_ID, 2025, week=1)

    assert len(rows) == 5
    assert {row["week"] for row in rows} == {1}
    game = next(row for row in rows if row["home_team_id"] == 2)
    assert game["away_team_id"] == 9
    assert game["home_score"] == 105.22
    assert game["away_score"] == 108.48
    assert game["home_team"] and game["away_team"]
    assert game["is_complete"] is True


def test_matchups_unknown_week_returns_empty_list(db):
    load_2025(db)

    assert get_matchups(db, TEST_LEAGUE_ID, 2025, week=99) == []


def test_champions_one_row_per_finished_season(db):
    load_2025(db)

    rows = get_champions(db, TEST_LEAGUE_ID)

    assert len(rows) == 1
    assert rows[0]["season"] == 2025
    assert rows[0]["team_id"] == 8
    assert rows[0]["wins"] == 9
    assert rows[0]["points_for"] == 1584.5


def test_champions_skips_in_progress_seasons(db):
    """An unfinished season has final_rank 0 for every team, so it has no champion."""
    save_teams(db, TEST_LEAGUE_ID, [team(1, wins=8, points_for=1200.0)])

    assert get_champions(db, TEST_LEAGUE_ID) == []


def test_records_finds_all_four_extremes(db):
    load_2025(db)

    found = get_records(db, TEST_LEAGUE_ID)

    assert set(found) == {
        "highest_score",
        "lowest_score",
        "biggest_blowout",
        "closest_game",
    }
    assert found["highest_score"]["score"] == 223.14
    assert found["lowest_score"]["score"] == 51.0
    assert found["biggest_blowout"]["margin"] == 97.58
    assert found["closest_game"]["margin"] == 0.6


def test_records_report_the_winning_side_of_a_margin(db):
    load_2025(db)

    found = get_records(db, TEST_LEAGUE_ID)

    blowout = found["biggest_blowout"]
    assert blowout["score"] > blowout["opponent_score"]
    assert blowout["team"] and blowout["opponent"]
    assert blowout["week"] == 7

    close = found["closest_game"]
    assert close["score"] > close["opponent_score"]


def test_records_count_a_team_whether_it_was_home_or_away(db):
    """Week 1 2025: team 9 away for 108.48, team 2 home for 105.22."""
    load_2025(db)

    found = get_records(db, TEST_LEAGUE_ID, season=2025)

    assert found["highest_score"]["team_id"] == 6
    assert found["lowest_score"]["team_id"] == 9


def test_records_ignore_incomplete_games(db):
    load_2025(db)

    save_matchups(
        db,
        TEST_LEAGUE_ID,
        [
            {
                "season": 2025,
                "week": 99,
                "home_team_id": 1,
                "away_team_id": 2,
                "home_score": 999.0,
                "away_score": 0.0,
                "playoff_tier": "NONE",
                "is_complete": False,
            }
        ],
    )

    assert get_records(db, TEST_LEAGUE_ID)["highest_score"]["score"] == 223.14


def test_records_unknown_season_returns_empty_dict(db):
    load_2025(db)

    assert get_records(db, TEST_LEAGUE_ID, season=1999) == {}
