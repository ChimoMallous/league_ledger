from fastapi import FastAPI

app = FastAPI(title="League Ledger")


@app.get("/health")
def health():
    return {"status": "ok"}
