"""Village Progression & War-Aware Upgrade Command Centre API endpoints."""

from datetime import datetime, timedelta, timezone
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from backend.database import repository as repo
from backend.database.connection import get_db
from backend.schemas.upgrade import (
    ProgressionGenerateRequest,
    ProgressionPlanResponse,
    WarScheduleInput,
    WarScheduleItem,
)
from backend.services.upgrade_service import generate_progression_plan
from shared.contracts import UpgradePlan, UpgradeTaskItem

router = APIRouter(prefix="/api/progression", tags=["Progression"])


@router.post("/generate-plan", response_model=ProgressionPlanResponse)
def generate_upgrade_plan(
    payload: ProgressionGenerateRequest,
    db: Session = Depends(get_db),
) -> ProgressionPlanResponse:
    """Calculate deterministic, war-aware upgrade schedule and persist tasks to SQLite."""
    try:
        return generate_progression_plan(db, payload)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.get("/{player_id}", response_model=UpgradePlan)
def get_player_progression(player_id: str, db: Session = Depends(get_db)) -> UpgradePlan:
    """Return persisted UpgradePlan tasks or generate initial deterministic schedule."""
    player = repo.get_player(db, player_id)
    if player is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Player '{player_id}' not found")

    rows = repo.list_upgrade_tasks(db, player_id)
    if not rows:
        resp = generate_progression_plan(
            db,
            ProgressionGenerateRequest(player_id=player_id, town_hall_level=player.town_hall_level),
        )
        return resp.primary_plan

    tasks = [
        UpgradeTaskItem(
            task_id=r.id,
            target_name=r.target_name,
            category=r.category,  # type: ignore[arg-type]
            current_level=r.current_level,
            target_level=r.target_level,
            resource_type=r.resource_type,  # type: ignore[arg-type]
            cost=r.cost,
            duration_hours=r.duration_hours,
            builder_slot=r.builder_slot,
            start_hour=r.start_hour,
            end_hour=r.end_hour,
            war_conflict=r.war_conflict,
        )
        for r in rows
    ]
    return UpgradePlan(
        player_id=player_id,
        town_hall_level=player.town_hall_level,
        tasks=tasks,
        recommendations=[f"Loaded {len(tasks)} persisted upgrade task(s) from SQLite."],
    )


@router.put("/{player_id}", response_model=ProgressionPlanResponse)
def update_player_progression(
    player_id: str,
    payload: ProgressionGenerateRequest,
    db: Session = Depends(get_db),
) -> ProgressionPlanResponse:
    """Update progression constraints/priorities and regenerate persisted schedule."""
    payload.player_id = player_id
    try:
        return generate_progression_plan(db, payload)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.get("/{player_id}/wars", response_model=list[WarScheduleItem])
def list_player_wars(player_id: str, db: Session = Depends(get_db)) -> list[WarScheduleItem]:
    """List upcoming war schedules for a player."""
    player = repo.get_player(db, player_id)
    if player is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Player '{player_id}' not found")
    wars = repo.list_war_schedules(db, player_id)
    return [
        WarScheduleItem(
            war_id=w.id,
            war_label=w.war_label,
            war_start=w.war_start,
            war_end=w.war_end,
            priority=w.priority,
        )
        for w in wars
    ]


@router.post("/{player_id}/wars", response_model=WarScheduleItem, status_code=status.HTTP_201_CREATED)
def add_player_war(
    player_id: str,
    payload: WarScheduleInput,
    db: Session = Depends(get_db),
) -> WarScheduleItem:
    """Add an upcoming war window for war-conflict scheduling."""
    player = repo.get_player(db, player_id)
    if player is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Player '{player_id}' not found")
    now = datetime.now(timezone.utc)
    start = now + timedelta(hours=payload.hours_from_now_start)
    end = start + timedelta(hours=payload.duration_hours)
    row = repo.create_war_schedule(
        db,
        war_id=f"war_{uuid4().hex[:8]}",
        player_id=player_id,
        war_label=payload.war_label,
        war_start=start,
        war_end=end,
        priority=payload.priority,
    )
    return WarScheduleItem(
        war_id=row.id,
        war_label=row.war_label,
        war_start=row.war_start,
        war_end=row.war_end,
        priority=row.priority,
    )
