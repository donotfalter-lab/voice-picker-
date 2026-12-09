import psycopg
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.config import settings
from app.db import get_conn
from app.routers import inventory, locations, orders

app = FastAPI(title="Nova Voice Picking API")

# Browsers block a page on one address (the React app, :5173) from reading
# responses from another (this API) unless the API says it's allowed.
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(orders.router)
app.include_router(inventory.router)
app.include_router(locations.router)


@app.get("/health")
def health():
    try:
        with get_conn() as conn:
            conn.execute("SELECT 1").fetchone()
    except psycopg.OperationalError:
        return JSONResponse(status_code=503, content={"status": "error", "db": "unreachable"})
    return {"status": "ok", "db": "ok"}
