import psycopg
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.config import settings
from app.db import get_conn
from app.picking import NotFound, PickError
from app.routers import inventory, locations, orders, picking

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
app.include_router(picking.router)


# Business-rule errors from picking.py become clear HTTP answers.
@app.exception_handler(PickError)
def pick_error_to_400(request: Request, exc: PickError):
    return JSONResponse(status_code=400, content={"detail": str(exc)})


@app.exception_handler(NotFound)
def not_found_to_404(request: Request, exc: NotFound):
    return JSONResponse(status_code=404, content={"detail": str(exc)})


@app.get("/health")
def health():
    try:
        with get_conn() as conn:
            conn.execute("SELECT 1").fetchone()
    except psycopg.OperationalError:
        return JSONResponse(status_code=503, content={"status": "error", "db": "unreachable"})
    return {"status": "ok", "db": "ok"}
