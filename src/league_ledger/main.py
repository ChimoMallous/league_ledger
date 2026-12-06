import psycopg
from fastapi import FastAPI
from fastapi.responses import JSONResponse

from league_ledger.db import connect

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
