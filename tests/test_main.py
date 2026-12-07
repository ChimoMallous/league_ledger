import psycopg
import pytest
from fastapi.testclient import TestClient

from league_ledger import main
from league_ledger.espn.client import ESPNUnavailable, LeagueIsPrivate, LeagueNotFound

client = TestClient(main.app)


class FakeConnection:
    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def execute(self, sql):
        return None


def test_health_ok_when_database_reachable(monkeypatch):
    monkeypatch.setattr(main, "connect", lambda: FakeConnection())

    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "ok"}


def test_health_503_when_database_unreachable(monkeypatch):
    def fake_connect():
        raise psycopg.OperationalError("connection refused")

    monkeypatch.setattr(main, "connect", fake_connect)

    response = client.get("/health")

    assert response.status_code == 503
    assert response.json() == {"status": "error", "database": "unavailable"}


def test_sync_returns_loaded_and_failed_seasons(monkeypatch):
    result = {"loaded": [2024, 2025], "failed": {2018: "LeagueIsPrivate"}}
    calls = []

    def fake_sync_league(conn, league_id, current_season):
        calls.append((league_id, current_season))
        return result

    monkeypatch.setattr(main, "connect", lambda: FakeConnection())
    monkeypatch.setattr(main, "sync_league", fake_sync_league)

    response = client.post("/leagues/2127/sync")

    assert response.status_code == 200
    assert response.json() == {
        "loaded": [2024, 2025],
        "failed": {"2018": "LeagueIsPrivate"},
    }
    assert calls == [(2127, main.CURRENT_SEASON)]


@pytest.mark.parametrize(
    ("error", "status_code"),
    [
        (LeagueNotFound("not found"), 404),
        (LeagueIsPrivate("private"), 401),
        (ESPNUnavailable("down"), 502),
    ],
)
def test_sync_maps_espn_errors_to_status_codes(monkeypatch, error, status_code):
    def fake_sync_league(conn, league_id, current_season):
        raise error

    monkeypatch.setattr(main, "connect", lambda: FakeConnection())
    monkeypatch.setattr(main, "sync_league", fake_sync_league)

    response = client.post("/leagues/2127/sync")

    assert response.status_code == status_code
    assert response.json() == {"detail": str(error)}


def test_sync_rejects_non_numeric_league_id():
    response = client.post("/leagues/abc/sync")

    assert response.status_code == 422


def test_standings_returns_rows(monkeypatch):
    rows = [{"team_id": 2, "name": "Team 2", "wins": 10}]
    calls = []

    def fake_get_standings(conn, league_id, season):
        calls.append((league_id, season))
        return rows

    monkeypatch.setattr(main, "connect", lambda: FakeConnection())
    monkeypatch.setattr(main, "get_standings", fake_get_standings)

    response = client.get("/leagues/2127/seasons/2025/standings")

    assert response.status_code == 200
    assert response.json() == rows
    assert calls == [(2127, 2025)]


def test_standings_404_when_no_rows(monkeypatch):
    monkeypatch.setattr(main, "connect", lambda: FakeConnection())
    monkeypatch.setattr(main, "get_standings", lambda conn, league_id, season: [])

    response = client.get("/leagues/2127/seasons/1999/standings")

    assert response.status_code == 404
    assert response.json() == {"detail": "No standings for league 2127 in 1999"}


def test_matchups_passes_week_filter(monkeypatch):
    calls = []

    def fake_get_matchups(conn, league_id, season, week):
        calls.append((league_id, season, week))
        return [{"week": 3}]

    monkeypatch.setattr(main, "connect", lambda: FakeConnection())
    monkeypatch.setattr(main, "get_matchups", fake_get_matchups)

    assert client.get("/leagues/2127/seasons/2025/matchups").status_code == 200
    assert client.get("/leagues/2127/seasons/2025/matchups?week=3").status_code == 200
    assert calls == [(2127, 2025, None), (2127, 2025, 3)]


def test_matchups_404_when_no_rows(monkeypatch):
    monkeypatch.setattr(main, "connect", lambda: FakeConnection())
    monkeypatch.setattr(main, "get_matchups", lambda conn, league_id, season, week: [])

    response = client.get("/leagues/2127/seasons/2025/matchups?week=99")

    assert response.status_code == 404


def test_matchups_rejects_non_numeric_week():
    response = client.get("/leagues/2127/seasons/2025/matchups?week=abc")

    assert response.status_code == 422
