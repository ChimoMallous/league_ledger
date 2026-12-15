from collections.abc import Iterator
from contextlib import asynccontextmanager
from typing import Annotated

import psycopg
from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.responses import JSONResponse
from psycopg_pool import PoolTimeout
from pydantic import BaseModel, Field

from league_ledger.ai.ask import NoAnswer, TooManyToolCalls, ask
from league_ledger.ai.gemini import GeminiError
from league_ledger.db import pool
from league_ledger.espn.client import ESPNUnavailable, LeagueIsPrivate, LeagueNotFound
from league_ledger.queries.champions import get_champions
from league_ledger.queries.head_to_head import get_head_to_head
from league_ledger.queries.leagues import get_league
from league_ledger.queries.luck import get_luck
from league_ledger.queries.matchups import get_matchups
from league_ledger.queries.records import get_best_seasons, get_records
from league_ledger.queries.standings import get_standings
from league_ledger.queries.streaks import get_streaks
from league_ledger.services.sync import sync_league

CURRENT_SEASON = 2026


@asynccontextmanager
async def lifespan(app: FastAPI):
    pool.open()
    yield
    pool.close()


app = FastAPI(title="League Ledger", lifespan=lifespan)


class Question(BaseModel):
    question: str = Field(min_length=3, max_length=500)


def db() -> Iterator[psycopg.Connection]:
    with pool.connection() as conn:
        yield conn


Db = Annotated[psycopg.Connection, Depends(db)]

# Private leagues need the browser cookies. They are forwarded to ESPN and
# nothing else: never stored, never written to the raw payload.
EspnS2 = Annotated[str | None, Header(alias="X-ESPN-S2")]
Swid = Annotated[str | None, Header(alias="X-ESPN-SWID")]


@app.get("/health")
def health():
    try:
        with pool.connection(timeout=5) as conn:
            conn.execute("select 1")
    except psycopg.OperationalError, PoolTimeout:
        return JSONResponse(
            status_code=503, content={"status": "error", "database": "unavailable"}
        )
    return {"status": "ok", "database": "ok"}


@app.post("/leagues/{league_id}/sync")
def sync(league_id: int, conn: Db, espn_s2: EspnS2 = None, swid: Swid = None) -> dict:
    """Load a league. Public leagues need no headers; private ones need both."""
    cookies = {"espn_s2": espn_s2, "SWID": swid} if espn_s2 and swid else None
    try:
        return sync_league(conn, league_id, CURRENT_SEASON, cookies)
    except LeagueNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except LeagueIsPrivate as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc
    except ESPNUnavailable as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.get("/leagues/{league_id}")
def league(league_id: int, conn: Db) -> dict:
    found = get_league(conn, league_id)
    if found is None:
        raise HTTPException(
            status_code=404, detail=f"League {league_id} has not been synced"
        )
    return found


@app.get("/leagues/{league_id}/champions")
def champions(league_id: int, conn: Db) -> list[dict]:
    rows = get_champions(conn, league_id)
    if not rows:
        raise HTTPException(
            status_code=404, detail=f"No finished seasons for league {league_id}"
        )
    return rows


@app.get("/leagues/{league_id}/records")
def records(league_id: int, conn: Db, season: int | None = None) -> dict:
    found = get_records(conn, league_id, season)
    if not found:
        raise HTTPException(
            status_code=404, detail=f"No completed games for league {league_id}"
        )
    return found


@app.get("/leagues/{league_id}/head-to-head")
def head_to_head(league_id: int, conn: Db, member_id: str | None = None) -> list[dict]:
    rows = get_head_to_head(conn, league_id, member_id)
    if not rows:
        raise HTTPException(
            status_code=404, detail=f"No completed games for league {league_id}"
        )
    return rows


@app.get("/leagues/{league_id}/seasons/{season}/standings")
def standings(league_id: int, season: int, conn: Db) -> list[dict]:
    rows = get_standings(conn, league_id, season)
    if not rows:
        raise HTTPException(
            status_code=404, detail=f"No standings for league {league_id} in {season}"
        )
    return rows


@app.get("/leagues/{league_id}/seasons/{season}/matchups")
def matchups(
    league_id: int, season: int, conn: Db, week: int | None = None
) -> list[dict]:
    rows = get_matchups(conn, league_id, season, week)
    if not rows:
        raise HTTPException(
            status_code=404, detail=f"No matchups for league {league_id} in {season}"
        )
    return rows


@app.get("/leagues/{league_id}/luck")
def luck(league_id: int, conn: Db, season: int | None = None) -> list[dict]:
    rows = get_luck(conn, league_id, season)
    if not rows:
        raise HTTPException(
            status_code=404, detail=f"No regular season games for league {league_id}"
        )
    return rows


@app.get("/leagues/{league_id}/streaks")
def streaks(league_id: int, conn: Db) -> list[dict]:
    rows = get_streaks(conn, league_id)
    if not rows:
        raise HTTPException(
            status_code=404, detail=f"No completed games for league {league_id}"
        )
    return rows


@app.get("/leagues/{league_id}/best-seasons")
def best_seasons(
    league_id: int, conn: Db, limit: int = 10, worst: bool = False
) -> list[dict]:
    rows = get_best_seasons(conn, league_id, limit, worst)
    if not rows:
        raise HTTPException(
            status_code=404, detail=f"No seasons for league {league_id}"
        )
    return rows


@app.post("/leagues/{league_id}/ask")
def ask_league(league_id: int, body: Question, conn: Db) -> dict:
    """Answer a question using only the query tools, and report which ones were used."""
    try:
        return ask(conn, league_id, body.question)
    except TooManyToolCalls as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except (GeminiError, NoAnswer) as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
