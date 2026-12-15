import json
from pathlib import Path

from conftest import TEST_LEAGUE_ID

from league_ledger.espn.parse import parse_matchups, parse_members, parse_teams
from league_ledger.load import save_league, save_matchups, save_members, save_teams
from league_ledger.queries.champions import get_champions
from league_ledger.queries.head_to_head import get_head_to_head
from league_ledger.queries.leagues import get_league
from league_ledger.queries.luck import get_luck
from league_ledger.queries.matchups import get_matchups
from league_ledger.queries.records import get_best_seasons, get_records
from league_ledger.queries.standings import get_standings
from league_ledger.queries.streaks import get_streaks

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
    # Team names are placeholders, so a row has to carry the manager to identify anyone.
    assert team1["member_id"].startswith("{")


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
    assert rows[0]["manager"]
    assert rows[0]["member_id"].startswith("{")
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
    assert blowout["manager"] and blowout["opponent_manager"]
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


def load_four_managers_one_week(db):
    """Scores 100, 90, 80, 70. Team 1 plays team 4, team 2 plays team 3.

    All-play wins are 3, 2, 1, 0, so expected wins are 1.0, 0.67, 0.33, 0.0. Teams 1
    and 2 won their real game, so team 2 banked a third of a win it did not earn and
    team 3 lost one it did.
    """
    save_members(
        db,
        TEST_LEAGUE_ID,
        [
            {"member_id": f"member-{i}", "display_name": f"Manager {i}"}
            for i in range(1, 5)
        ],
    )
    save_teams(
        db, TEST_LEAGUE_ID, [team(i, wins=0, points_for=0.0) for i in range(1, 5)]
    )
    save_matchups(
        db,
        TEST_LEAGUE_ID,
        [game(1, 1, 4, 100.0, 70.0), game(1, 2, 3, 90.0, 80.0)],
    )


def test_luck_expected_wins_come_from_all_play(db):
    load_four_managers_one_week(db)

    rows = {row["member_id"]: row for row in get_luck(db, TEST_LEAGUE_ID)}

    assert [rows[f"member-{i}"]["all_play_wins"] for i in (1, 2, 3, 4)] == [3, 2, 1, 0]
    assert rows["member-1"]["expected_wins"] == 1.0
    assert rows["member-2"]["expected_wins"] == 0.67
    assert rows["member-3"]["expected_wins"] == 0.33
    assert rows["member-4"]["expected_wins"] == 0.0


def test_luck_is_the_gap_between_real_and_expected_wins(db):
    load_four_managers_one_week(db)

    rows = {row["member_id"]: row for row in get_luck(db, TEST_LEAGUE_ID)}

    # Beat everyone and won: deserved it.
    assert rows["member-1"]["luck"] == 0.0
    # Second best score, but drew the third best as an opponent.
    assert rows["member-2"]["luck"] == 0.33
    assert rows["member-2"]["points_for"] == 90.0
    assert rows["member-2"]["points_against"] == 80.0
    assert rows["member-3"]["luck"] == -0.33
    assert rows["member-4"]["luck"] == 0.0


def test_luck_sums_to_zero_across_the_league(db):
    """The invariant. Every game one manager wins is a game another loses, so the
    column has to cancel out. Rounding leaves at most a cent per manager."""
    load_2025(db)

    rows = get_luck(db, TEST_LEAGUE_ID)

    assert len(rows) == 10
    assert abs(sum(row["luck"] for row in rows)) < 0.05


def test_luck_ignores_playoff_games(db):
    load_four_managers_one_week(db)
    save_matchups(
        db,
        TEST_LEAGUE_ID,
        [{**game(2, 1, 2, 200.0, 10.0), "playoff_tier": "WINNERS_BRACKET"}],
    )

    rows = {row["member_id"]: row for row in get_luck(db, TEST_LEAGUE_ID)}

    assert rows["member-1"]["games"] == 1
    assert rows["member-1"]["luck"] == 0.0


def test_luck_counts_a_tie_as_half_a_win(db):
    load_three_managers(db)

    rows = {row["member_id"]: row for row in get_luck(db, TEST_LEAGUE_ID)}

    # Week 3 was 105.0 against 105.0.
    assert rows["member-2"]["ties"] == 1
    assert rows["member-3"]["ties"] == 1
    assert abs(sum(row["luck"] for row in rows.values())) < 0.05


def test_luck_filtered_to_one_season(db):
    load_2025(db)

    assert get_luck(db, TEST_LEAGUE_ID, season=1999) == []
    assert len(get_luck(db, TEST_LEAGUE_ID, season=2025)) == 10


def load_streak_games(db):
    """Manager 1 wins the last two games of 2025 and the first two of 2026, then loses.

    The run crosses a season boundary on purpose: that is where taking min(season) and
    min(week) separately reports a span that never happened.
    """
    save_members(
        db,
        TEST_LEAGUE_ID,
        [{"member_id": f"member-{i}", "display_name": f"Manager {i}"} for i in (1, 2)],
    )
    save_teams(
        db,
        TEST_LEAGUE_ID,
        [
            {**team(i, wins=2, points_for=500.0), "season": season}
            for season in (2025, 2026)
            for i in (1, 2)
        ],
    )
    save_matchups(
        db,
        TEST_LEAGUE_ID,
        [
            {**game(16, 1, 2, 120.0, 100.0), "season": 2025},
            {**game(17, 1, 2, 120.0, 100.0), "season": 2025},
            game(1, 1, 2, 120.0, 100.0),
            game(2, 1, 2, 120.0, 100.0),
            game(3, 1, 2, 100.0, 120.0),
        ],
    )


def test_streaks_span_seasons(db):
    load_streak_games(db)

    rows = {row["member_id"]: row for row in get_streaks(db, TEST_LEAGUE_ID)}

    winner = rows["member-1"]
    assert winner["longest_win_streak"] == 4
    assert winner["win_streak_started"] == "2025 w16"
    assert winner["win_streak_ended"] == "2026 w2"
    assert winner["longest_loss_streak"] == 1


def test_streaks_are_mirrored_for_the_opponent(db):
    load_streak_games(db)

    loser = next(
        row for row in get_streaks(db, TEST_LEAGUE_ID) if row["member_id"] == "member-2"
    )

    assert loser["longest_loss_streak"] == 4
    assert loser["loss_streak_started"] == "2025 w16"
    assert loser["loss_streak_ended"] == "2026 w2"


def test_streaks_are_broken_by_a_tie(db):
    load_streak_games(db)
    save_matchups(db, TEST_LEAGUE_ID, [game(1, 1, 2, 110.0, 110.0)])

    winner = next(
        row for row in get_streaks(db, TEST_LEAGUE_ID) if row["member_id"] == "member-1"
    )

    # The tie replaces the 2026 week 1 win, leaving 2025 w16 to w17 and 2026 w2 alone.
    assert winner["longest_win_streak"] == 2
    assert winner["win_streak_ended"] == "2025 w17"


def test_streaks_unsynced_league_returns_empty_list(db):
    assert get_streaks(db, TEST_LEAGUE_ID) == []


def test_best_seasons_ranked_by_points_per_game(db):
    load_2025(db)

    rows = get_best_seasons(db, TEST_LEAGUE_ID)

    assert len(rows) == 10
    ppg = [row["points_per_game"] for row in rows]
    assert ppg == sorted(ppg, reverse=True)
    assert rows[0]["points_per_game"] == max(ppg)


def test_best_seasons_worst_reverses_the_order(db):
    load_2025(db)

    best = get_best_seasons(db, TEST_LEAGUE_ID)
    worst = get_best_seasons(db, TEST_LEAGUE_ID, worst=True)

    assert best[0]["team_id"] == worst[-1]["team_id"]
    assert worst[0]["points_per_game"] < best[0]["points_per_game"]


def test_best_seasons_respects_limit(db):
    load_2025(db)

    assert len(get_best_seasons(db, TEST_LEAGUE_ID, limit=3)) == 3


def test_best_seasons_compares_a_short_season_fairly(db):
    """Per game, not total, so a half finished season is not automatically worst."""
    save_teams(
        db,
        TEST_LEAGUE_ID,
        [
            {**team(1, wins=2, points_for=300.0), "losses": 1},  # 3 games, 100.0 ppg
            {**team(2, wins=8, points_for=700.0), "losses": 6},  # 14 games, 50.0 ppg
        ],
    )

    rows = get_best_seasons(db, TEST_LEAGUE_ID)

    assert [row["team_id"] for row in rows] == [1, 2]
    assert rows[0]["points_per_game"] == 100.0
