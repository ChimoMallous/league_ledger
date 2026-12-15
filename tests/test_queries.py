import json
from pathlib import Path

from conftest import TEST_LEAGUE_ID

from league_ledger.espn.parse import parse_matchups, parse_members, parse_teams
from league_ledger.load import save_league, save_matchups, save_members, save_teams
from league_ledger.queries.champions import get_champions
from league_ledger.queries.head_to_head import get_head_to_head
from league_ledger.queries.leagues import get_league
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
    save_members(db, TEST_LEAGUE_ID, parse_members(teams))
    save_teams(db, TEST_LEAGUE_ID, parse_teams(teams))
    save_matchups(db, TEST_LEAGUE_ID, parse_matchups(matchups))


def game(week, home_team_id, away_team_id, home_score, away_score):
    return {
        "season": 2026,
        "week": week,
        "home_team_id": home_team_id,
        "away_team_id": away_team_id,
        "home_score": home_score,
        "away_score": away_score,
        "playoff_tier": "NONE",
        "is_complete": True,
    }


def load_three_managers(db):
    """Teams 1, 2 and 3 owned by member-1, member-2, member-3. A round robin."""
    save_members(
        db,
        TEST_LEAGUE_ID,
        [
            {"member_id": f"member-{i}", "display_name": f"Manager {i}"}
            for i in (1, 2, 3)
        ],
    )
    save_teams(
        db,
        TEST_LEAGUE_ID,
        [team(i, wins=1, points_for=300.0) for i in (1, 2, 3)],
    )
    save_matchups(
        db,
        TEST_LEAGUE_ID,
        [
            game(1, 1, 2, 110.0, 100.0),
            game(2, 1, 3, 90.0, 120.0),
            game(3, 2, 3, 105.0, 105.0),
        ],
    )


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


def test_head_to_head_every_ordered_pair(db):
    load_three_managers(db)

    rows = get_head_to_head(db, TEST_LEAGUE_ID)

    # 3 managers, each against the other 2.
    assert len(rows) == 6
    assert sum(row["games"] for row in rows) == 6
    assert sum(row["wins"] for row in rows) == 2
    assert sum(row["ties"] for row in rows) == 2


def test_head_to_head_records_are_mirrored(db):
    load_three_managers(db)

    rows = {
        (r["member_id"], r["opponent_id"]): r
        for r in get_head_to_head(db, TEST_LEAGUE_ID)
    }

    one_vs_two = rows[("member-1", "member-2")]
    two_vs_one = rows[("member-2", "member-1")]
    assert (one_vs_two["wins"], one_vs_two["losses"]) == (1, 0)
    assert (two_vs_one["wins"], two_vs_one["losses"]) == (0, 1)
    assert one_vs_two["points_for"] == two_vs_one["points_against"] == 110.0
    assert one_vs_two["manager"] == "Manager 1"
    assert one_vs_two["opponent"] == "Manager 2"


def test_head_to_head_filtered_to_one_manager(db):
    load_three_managers(db)

    rows = get_head_to_head(db, TEST_LEAGUE_ID, member_id="member-1")

    assert {row["opponent_id"] for row in rows} == {"member-2", "member-3"}


def test_head_to_head_merges_aliased_accounts(db):
    """member-2 is really member-1 under a second login, so their games combine."""
    load_three_managers(db)
    db.execute(
        "insert into member_aliases values (%s, 'member-2', 'member-1')",
        (TEST_LEAGUE_ID,),
    )

    rows = get_head_to_head(db, TEST_LEAGUE_ID)

    # Only member-1 and member-3 remain, and week 1 was the merged manager playing
    # themselves, so it drops out.
    assert {row["member_id"] for row in rows} == {"member-1", "member-3"}
    merged = next(row for row in rows if row["member_id"] == "member-1")
    assert merged["games"] == 2
    assert (merged["wins"], merged["losses"], merged["ties"]) == (0, 1, 1)


def test_head_to_head_ignores_incomplete_games(db):
    load_three_managers(db)
    save_matchups(
        db, TEST_LEAGUE_ID, [{**game(4, 1, 2, 200.0, 0.0), "is_complete": False}]
    )

    rows = get_head_to_head(db, TEST_LEAGUE_ID, member_id="member-1")

    assert sum(row["games"] for row in rows) == 2


def test_head_to_head_unsynced_league_returns_empty_list(db):
    assert get_head_to_head(db, TEST_LEAGUE_ID) == []


def test_league_summary_counts_seasons_and_games(db):
    load_2025(db)
    save_league(db, TEST_LEAGUE_ID, "League of Clutch", 2019)

    found = get_league(db, TEST_LEAGUE_ID)

    assert found["name"] == "League of Clutch"
    assert found["first_season"] == 2019
    assert found["last_season"] == 2025
    # 84 of the 85 scheduled games were played. One week 16 consolation game sits
    # in the schedule with both teams on 0.0.
    assert found["games"] == 84
    assert found["last_synced_at"] is not None

    # 11 accounts for 10 teams: one manager has a second, unused login.
    members = found["members"]
    assert len(members) == 11
    assert sum(m["seasons"] for m in members) == 10
    assert sum(1 for m in members if m["seasons"] == 0) == 1


def test_league_summary_unsynced_league_returns_none(db):
    assert get_league(db, TEST_LEAGUE_ID) is None
