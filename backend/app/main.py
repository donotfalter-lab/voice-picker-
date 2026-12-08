import psycopg
from fastapi import FastAPI
from fastapi.responses import JSONResponse

from app.db import get_conn

app = FastAPI(title="Nova Voice Picking API")


@app.get("/health")
def health():
    try:
        with get_conn() as conn:
            conn.execute("SELECT 1").fetchone()
    except psycopg.OperationalError:
        return JSONResponse(status_code=503, content={"status": "error", "db": "unreachable"})
    return {"status": "ok", "db": "ok"}
