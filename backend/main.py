"""Minimal FastAPI backend for WARROOM AI (Phase 1 Foundation)."""

import logging
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import inspect, text
from sqlalchemy.orm import Session

from backend.api.agents import router as agents_router
from backend.api.battle import router as battle_router
from backend.api.player import router as player_router
from backend.api.progression import router as progression_router
from backend.config import get_settings
from backend.database.connection import SessionLocal, engine, get_db, init_db
from backend.database.models import AttackPlanRecord
from backend.database.seed import seed_demo_data
from shared.contracts import HealthResponse, SystemStatusResponse

settings = get_settings()
logging.basicConfig(level=getattr(logging, settings.log_level.upper(), logging.INFO))
logger = logging.getLogger("warroom.backend")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Initialize SQLite schema and seed sample data on startup."""
    logger.info("Initializing WARROOM AI database...")
    init_db()
    if settings.demo_mode:
        with SessionLocal() as db:
            seed_demo_data(db)
    logger.info("Database initialized successfully.")
    yield


app = FastAPI(
    title="WARROOM AI Backend",
    description="Adaptive multi-agent Clash of Clans strategic command centre API.",
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://127.0.0.1:8501", "http://localhost:8501"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(player_router)
app.include_router(battle_router)
app.include_router(agents_router)
app.include_router(progression_router)


@app.get("/health", response_model=HealthResponse, tags=["System"])
def health_check(db: Session = Depends(get_db)) -> HealthResponse:
    """Verify backend process and SQLite database connectivity."""
    try:
        db.execute(text("SELECT 1"))
        db_status = "connected"
        overall = "ok"
    except Exception as exc:
        logger.exception("Database health check failed: %s", exc)
        db_status = "error"
        overall = "degraded"

    return HealthResponse(
        status=overall,
        database=db_status,
        demo_mode=settings.demo_mode,
    )


@app.get("/api/status", response_model=SystemStatusResponse, tags=["System"])
def system_status(db: Session = Depends(get_db)) -> SystemStatusResponse:
    """Return runtime configuration, initialized DB tables, and active session count."""
    table_names = sorted(inspect(engine).get_table_names())
    active_sessions = db.query(AttackPlanRecord).count()

    return SystemStatusResponse(
        phase="Phase 8 — MVP Complete (All 8 Phases Integrated)",
        demo_mode=settings.demo_mode,
        llm_configured=settings.llm_configured,
        coc_api_configured=settings.coc_api_configured,
        database_tables=table_names,
        active_sessions=active_sessions,
    )
