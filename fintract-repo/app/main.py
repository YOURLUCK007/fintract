"""FinTract FastAPI application entrypoint."""
import os

from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from .config import settings
from .database import engine, init_db
from .ml.categorizer import train_model
from .routers import (
    analytics,
    auth,
    budget,
    coach,
    chat,
    expenses,
    forecast,
    goals,
    invest,
    networth,
    notifications,
    payments,
    planner,
    reports,
    simulate,
    subscriptions,
    ws,
)
from .utils import rate_limiter

app = FastAPI(
    title=settings.app_name,
    version="1.0.0",
    description="AI-powered personal finance platform — expenses, forecasting, investments, and a grounded AI assistant.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_list or ["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def rate_limit_middleware(request: Request, call_next):
    # Skip limiting for docs and health probes.
    if request.url.path.startswith(("/docs", "/openapi", "/redoc", "/health")):
        return await call_next(request)
    client = request.client.host if request.client else "anon"
    if not rate_limiter.allow(client):
        return JSONResponse(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            content={"detail": "Rate limit exceeded. Please slow down."},
        )
    return await call_next(request)


@app.on_event("startup")
def on_startup() -> None:
    init_db()
    train_model(save=True)  # ensure categorizer artifact exists
    if os.getenv("RENDER"):
        # A mail provider outage must not delay app startup or the health check.
        from threading import Thread
        from .mail import check_sender
        Thread(target=check_sender, daemon=True).start()


@app.get("/health", tags=["system"])
def health() -> dict:
    return {"status": "ok", "app": settings.app_name, "version": app.version}


@app.get("/health/database", tags=["system"])
def database_health() -> JSONResponse:
    """Check the application schema without fetching records or exposing connection details."""
    headers = {"Cache-Control": "no-store"}
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT id, saved_amount FROM goals WHERE 1 = 0"))
            connection.execute(text("SELECT id, revoked_at FROM login_sessions WHERE 1 = 0"))
            connection.execute(text("SELECT user_id, sent_at FROM password_resets WHERE 1 = 0"))
            connection.execute(text("SELECT mailbox, verified_user_id FROM gmail_verifications WHERE 1 = 0"))
    except SQLAlchemyError:
        return JSONResponse({"status": "unavailable"}, status_code=503, headers=headers)
    return JSONResponse(
        {"status": "ok", "storage": "local" if engine.dialect.name == "sqlite" else "external"},
        headers=headers,
    )


for r in (auth, expenses, analytics, forecast, invest, goals, notifications, chat,
          budget, coach, subscriptions, networth, simulate, reports, planner, payments, ws):
    app.include_router(r.router)

# Serve the front-end (single-origin deployment). Mounted last so /api and /ws win.
_FRONTEND_DIR = os.getenv(
    "FRONTEND_DIR",
    os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "static")),
)
if os.path.isdir(_FRONTEND_DIR):
    app.mount("/", StaticFiles(directory=_FRONTEND_DIR, html=True), name="frontend")
