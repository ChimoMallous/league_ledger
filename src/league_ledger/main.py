import psycopg
from fastapi import FastAPI, HTTPException
from fastapi.responses import JSONResponse

from league_ledger.db import connect
from league_ledger.espn.client import ESPNUnavailable, LeagueIsPrivate, LeagueNotFound
from league_ledger.services.sync import sync_league

CURRENT_SEASON = 2026

app = FastAPI(title="League Ledger")


@app.get("/health")
def health():
    try:
        with connect() as conn:
            conn.execute("select 1")
    except psycopg.OperationalError:
        return JSONResponse(
            status_code=503, content={"status": "error", "database": "unavailable"}
        )
    return {"status": "ok", "database": "ok"}


@app.post("/leagues/{league_id}/sync")
def sync(league_id: int) -> dict:
    try:
        with connect() as conn:
            return sync_league(conn, league_id, CURRENT_SEASON)
    except LeagueNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except LeagueIsPrivate as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc
    except ESPNUnavailable as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
