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
