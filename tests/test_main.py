import psycopg
from fastapi.testclient import TestClient

from league_ledger import main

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
