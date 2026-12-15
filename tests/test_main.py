import psycopg
import pytest
from fastapi.testclient import TestClient
from psycopg_pool import PoolTimeout

from league_ledger import main
from league_ledger.espn.client import ESPNUnavailable, LeagueIsPrivate, LeagueNotFound

client = TestClient(main.app)


class FakeConnection:
    def execute(self, sql):
        return None


@pytest.fixture(autouse=True)
def fake_db():
    """Hand every route a stand-in connection instead of opening the pool."""
    main.app.dependency_overrides[main.db] = lambda: FakeConnection()
    yield
    main.app.dependency_overrides.clear()


class FakePool:
    """Stands in for the pool in /health, which does not use the dependency."""

    def __init__(self, error=None):
        self.error = error

    def connection(self, timeout=None):
        if self.error:
            raise self.error
        return self

    def __enter__(self):
        return FakeConnection()

    def __exit__(self, *args):
        return False


def test_health_ok_when_database_reachable(monkeypatch):
    monkeypatch.setattr(main, "pool", FakePool())

    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "ok"}


@pytest.mark.parametrize(
    "error", [psycopg.OperationalError("connection refused"), PoolTimeout("no slot")]
)
def test_health_503_when_database_unreachable(monkeypatch, error):
    monkeypatch.setattr(main, "pool", FakePool(error))

    response = client.get("/health")

    assert response.status_code == 503
    assert response.json() == {"status": "error", "database": "unavailable"}


def test_sync_returns_loaded_and_failed_seasons(monkeypatch):
    result = {"loaded": [2024, 2025], "failed": {2018: "LeagueIsPrivate"}}
    calls = []

    def fake_sync_league(conn, league_id, current_season, cookies):
        calls.append((league_id, current_season, cookies))
        return result

    monkeypatch.setattr(main, "sync_league", fake_sync_league)

    response = client.post("/leagues/2127/sync")

    assert response.status_code == 200
    assert response.json() == {
        "loaded": [2024, 2025],
        "failed": {"2018": "LeagueIsPrivate"},
    }
    assert calls == [(2127, main.CURRENT_SEASON, None)]


@pytest.mark.parametrize(
    ("error", "status_code"),
    [
        (LeagueNotFound("not found"), 404),
        (LeagueIsPrivate("private"), 401),
        (ESPNUnavailable("down"), 502),
    ],
)
def test_sync_maps_espn_errors_to_status_codes(monkeypatch, error, status_code):
    def fake_sync_league(conn, league_id, current_season, cookies):
        raise error

    monkeypatch.setattr(main, "sync_league", fake_sync_league)

    response = client.post("/leagues/2127/sync")

    assert response.status_code == status_code
    assert response.json() == {"detail": str(error)}


def test_sync_forwards_espn_cookies(monkeypatch):
    calls = []

    def fake_sync_league(conn, league_id, current_season, cookies):
        calls.append(cookies)
        return {"loaded": [2025], "failed": {}}

    monkeypatch.setattr(main, "sync_league", fake_sync_league)

    client.post(
        "/leagues/2127/sync",
        headers={"X-ESPN-S2": "cookie-value", "X-ESPN-SWID": "{swid}"},
    )

    assert calls == [{"espn_s2": "cookie-value", "SWID": "{swid}"}]


@pytest.mark.parametrize(
    "headers",
    [{}, {"X-ESPN-S2": "only-one"}, {"X-ESPN-SWID": "{only-one}"}],
)
def test_sync_sends_no_cookies_unless_both_are_given(monkeypatch, headers):
    calls = []

    def fake_sync_league(conn, league_id, current_season, cookies):
        calls.append(cookies)
        return {"loaded": [], "failed": {}}

    monkeypatch.setattr(main, "sync_league", fake_sync_league)

    client.post("/leagues/2127/sync", headers=headers)

    assert calls == [None]


def test_sync_does_not_store_cookies_in_the_response(monkeypatch):
    """A leaked cookie in a response body would end up in logs and screenshots."""

    def fake_sync_league(conn, league_id, current_season, cookies):
        return {"loaded": [2025], "failed": {}}

    monkeypatch.setattr(main, "sync_league", fake_sync_league)

    response = client.post(
        "/leagues/2127/sync",
        headers={"X-ESPN-S2": "secret", "X-ESPN-SWID": "{swid}"},
    )

    assert "secret" not in response.text


def test_sync_rejects_non_numeric_league_id():
    response = client.post("/leagues/abc/sync")

    assert response.status_code == 422


def test_standings_returns_rows(monkeypatch):
    rows = [{"team_id": 2, "name": "Team 2", "wins": 10}]
    calls = []

    def fake_get_standings(conn, league_id, season):
        calls.append((league_id, season))
        return rows

    monkeypatch.setattr(main, "get_standings", fake_get_standings)

    response = client.get("/leagues/2127/seasons/2025/standings")

    assert response.status_code == 200
    assert response.json() == rows
    assert calls == [(2127, 2025)]


def test_standings_404_when_no_rows(monkeypatch):
    monkeypatch.setattr(main, "get_standings", lambda conn, league_id, season: [])

    response = client.get("/leagues/2127/seasons/1999/standings")

    assert response.status_code == 404
    assert response.json() == {"detail": "No standings for league 2127 in 1999"}


def test_matchups_passes_week_filter(monkeypatch):
    calls = []

    def fake_get_matchups(conn, league_id, season, week):
        calls.append((league_id, season, week))
        return [{"week": 3}]

    monkeypatch.setattr(main, "get_matchups", fake_get_matchups)

    assert client.get("/leagues/2127/seasons/2025/matchups").status_code == 200
    assert client.get("/leagues/2127/seasons/2025/matchups?week=3").status_code == 200
    assert calls == [(2127, 2025, None), (2127, 2025, 3)]


def test_matchups_404_when_no_rows(monkeypatch):
    monkeypatch.setattr(main, "get_matchups", lambda conn, league_id, season, week: [])

    response = client.get("/leagues/2127/seasons/2025/matchups?week=99")

    assert response.status_code == 404


def test_matchups_rejects_non_numeric_week():
    response = client.get("/leagues/2127/seasons/2025/matchups?week=abc")

    assert response.status_code == 422


def test_champions_returns_rows(monkeypatch):
    rows = [{"season": 2025, "team_id": 8, "name": "Team 8"}]
    monkeypatch.setattr(main, "get_champions", lambda conn, league_id: rows)

    response = client.get("/leagues/2127/champions")

    assert response.status_code == 200
    assert response.json() == rows


def test_champions_404_when_no_finished_seasons(monkeypatch):
    monkeypatch.setattr(main, "get_champions", lambda conn, league_id: [])

    response = client.get("/leagues/2127/champions")

    assert response.status_code == 404
    assert response.json() == {"detail": "No finished seasons for league 2127"}


def test_records_passes_season_filter(monkeypatch):
    calls = []

    def fake_get_records(conn, league_id, season):
        calls.append((league_id, season))
        return {"highest_score": {"score": 223.14}}

    monkeypatch.setattr(main, "get_records", fake_get_records)

    assert client.get("/leagues/2127/records").status_code == 200
    assert client.get("/leagues/2127/records?season=2025").status_code == 200
    assert calls == [(2127, None), (2127, 2025)]


def test_records_404_when_no_completed_games(monkeypatch):
    monkeypatch.setattr(main, "get_records", lambda conn, league_id, season: {})

    response = client.get("/leagues/2127/records")

    assert response.status_code == 404


def test_league_returns_summary(monkeypatch):
    summary = {"league_id": 2127, "name": "League of Clutch", "members": []}
    monkeypatch.setattr(main, "get_league", lambda conn, league_id: summary)

    response = client.get("/leagues/2127")

    assert response.status_code == 200
    assert response.json() == summary


def test_league_404_when_not_synced(monkeypatch):
    monkeypatch.setattr(main, "get_league", lambda conn, league_id: None)

    response = client.get("/leagues/2127")

    assert response.status_code == 404
    assert response.json() == {"detail": "League 2127 has not been synced"}


def test_head_to_head_passes_member_filter(monkeypatch):
    calls = []

    def fake_get_head_to_head(conn, league_id, member_id):
        calls.append((league_id, member_id))
        return [{"wins": 13}]

    monkeypatch.setattr(main, "get_head_to_head", fake_get_head_to_head)

    assert client.get("/leagues/2127/head-to-head").status_code == 200
    assert client.get("/leagues/2127/head-to-head?member_id=abc").status_code == 200
    assert calls == [(2127, None), (2127, "abc")]


def test_head_to_head_404_when_no_games(monkeypatch):
    monkeypatch.setattr(main, "get_head_to_head", lambda conn, league_id, member_id: [])

    assert client.get("/leagues/2127/head-to-head").status_code == 404


def test_luck_passes_season_filter(monkeypatch):
    calls = []

    def fake_get_luck(conn, league_id, season):
        calls.append((league_id, season))
        return [{"luck": 8.39}]

    monkeypatch.setattr(main, "get_luck", fake_get_luck)

    assert client.get("/leagues/2127/luck").status_code == 200
    assert client.get("/leagues/2127/luck?season=2025").status_code == 200
    assert calls == [(2127, None), (2127, 2025)]


def test_luck_404_when_no_regular_season_games(monkeypatch):
    monkeypatch.setattr(main, "get_luck", lambda conn, league_id, season: [])

    assert client.get("/leagues/2127/luck").status_code == 404


def test_streaks_returns_rows(monkeypatch):
    monkeypatch.setattr(
        main, "get_streaks", lambda conn, league_id: [{"longest_win_streak": 13}]
    )

    response = client.get("/leagues/2127/streaks")

    assert response.status_code == 200
    assert response.json() == [{"longest_win_streak": 13}]


def test_streaks_404_when_no_games(monkeypatch):
    monkeypatch.setattr(main, "get_streaks", lambda conn, league_id: [])

    assert client.get("/leagues/2127/streaks").status_code == 404


def test_best_seasons_passes_limit_and_worst(monkeypatch):
    calls = []

    def fake_get_best_seasons(conn, league_id, limit, worst):
        calls.append((league_id, limit, worst))
        return [{"season": 2020}]

    monkeypatch.setattr(main, "get_best_seasons", fake_get_best_seasons)

    assert client.get("/leagues/2127/best-seasons").status_code == 200
    assert (
        client.get("/leagues/2127/best-seasons?limit=3&worst=true").status_code == 200
    )
    assert calls == [(2127, 10, False), (2127, 3, True)]


def test_best_seasons_404_when_no_seasons(monkeypatch):
    monkeypatch.setattr(
        main, "get_best_seasons", lambda conn, league_id, limit, worst: []
    )

    assert client.get("/leagues/2127/best-seasons").status_code == 404


def test_ask_returns_the_answer_and_the_tools_used(monkeypatch):
    result = {"question": "q", "answer": "a", "tool_calls": [], "model": "flash-lite"}
    calls = []

    def fake_ask(conn, league_id, question):
        calls.append((league_id, question))
        return result

    monkeypatch.setattr(main, "ask", fake_ask)

    response = client.post("/leagues/2127/ask", json={"question": "Who is unluckiest?"})

    assert response.status_code == 200
    assert response.json() == result
    assert calls == [(2127, "Who is unluckiest?")]


def test_ask_rejects_an_empty_question():
    assert client.post("/leagues/2127/ask", json={"question": ""}).status_code == 422


def test_ask_rejects_a_missing_question():
    assert client.post("/leagues/2127/ask", json={}).status_code == 422


@pytest.mark.parametrize(
    ("error", "status_code"),
    [
        (main.TooManyToolCalls("too many"), 422),
        (main.GeminiError("rate limited"), 502),
        (main.NoAnswer("no candidate"), 502),
    ],
)
def test_ask_maps_failures_to_status_codes(monkeypatch, error, status_code):
    def fake_ask(conn, league_id, question):
        raise error

    monkeypatch.setattr(main, "ask", fake_ask)

    response = client.post("/leagues/2127/ask", json={"question": "Who won?"})

    assert response.status_code == status_code
