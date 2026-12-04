"""Agent activity events and pause/resume control API endpoints."""

from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from backend.database import repository as repo
from backend.database.connection import get_db
from shared.contracts import AgentEvent

router = APIRouter(prefix="/api/agents", tags=["Agents"])


@router.get("/{session_id}/events", response_model=list[AgentEvent])
def get_session_events(session_id: str, db: Session = Depends(get_db)) -> list[AgentEvent]:
    """Return persisted AgentEvent log for a War Council session."""
    plan = repo.get_attack_plan_by_session(db, session_id)
    if plan is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Session '{session_id}' not found")
    return repo.list_agent_events(db, session_id)


@router.post("/{session_id}/pause", response_model=AgentEvent)
def pause_session(session_id: str, db: Session = Depends(get_db)) -> AgentEvent:
    """Record a safe checkpoint pause event for human review (does not control the live game)."""
    plan = repo.get_attack_plan_by_session(db, session_id)
    if plan is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Session '{session_id}' not found")
    evt = AgentEvent(
        event_id=f"evt_{uuid4().hex[:10]}",
        session_id=session_id,
        agent="System",
        status="paused",
        summary="Workflow paused at human review checkpoint.",
    )
    repo.add_agent_event(db, evt)
    return evt


@router.post("/{session_id}/resume", response_model=AgentEvent)
def resume_session(session_id: str, db: Session = Depends(get_db)) -> AgentEvent:
    """Record a checkpoint resume event."""
    plan = repo.get_attack_plan_by_session(db, session_id)
    if plan is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Session '{session_id}' not found")
    evt = AgentEvent(
        event_id=f"evt_{uuid4().hex[:10]}",
        session_id=session_id,
        agent="System",
        status="resumed",
        summary="Workflow resumed by commander.",
    )
    repo.add_agent_event(db, evt)
    return evt
