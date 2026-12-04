"""Battle Intelligence & Base Analysis API endpoints."""

from pathlib import Path
from typing import Optional
from uuid import uuid4

from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from backend.agents.critic import run_critic
from backend.agents.reviewer import run_chief_reviewer
from backend.agents.strategist import run_strategist_revision
from backend.agents.workflow import execute_war_council
from backend.database import repository as repo
from backend.database.connection import get_db
from backend.schemas.battle import BaseCorrectionRequest, BattleSessionResponse, GeneratePlanRequest
from backend.services.blueprint_service import generate_attack_blueprint
from backend.services.vision_service import (
    analyse_enemy_base,
    ensure_sample_base_images,
    load_sample_fixtures,
    render_detection_preview,
)
from shared.contracts import AgentEvent, BaseAnalysis, FinalAttackPlan

router = APIRouter(prefix="/api/battle", tags=["Battle"])


class RevisionRequest(BaseModel):
    notes: str = ""


@router.get("/sample-bases")
def list_sample_bases() -> dict:
    """List built-in deterministic sample enemy bases."""
    ensure_sample_base_images()
    fixtures = load_sample_fixtures()
    return {
        "sample_bases": [
            {
                "key": key,
                "title": spec["title"],
                "town_hall_level": spec["town_hall_level"],
                "characteristics": spec.get("base_characteristics", []),
            }
            for key, spec in fixtures.items()
        ]
    }


@router.get("/bases", response_model=list[BaseAnalysis])
def list_saved_bases(limit: int = 20, db: Session = Depends(get_db)) -> list[BaseAnalysis]:
    """Return persisted BaseAnalysis records."""
    return repo.list_base_analyses(db, limit=limit)


@router.get("/base/{base_id}", response_model=BaseAnalysis)
def get_base(base_id: str, db: Session = Depends(get_db)) -> BaseAnalysis:
    """Retrieve a persisted BaseAnalysis by ID."""
    analysis = repo.get_base_analysis(db, base_id)
    if analysis is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"BaseAnalysis '{base_id}' not found")
    return analysis


@router.get("/base/{base_id}/preview")
def get_base_preview(base_id: str, raw: bool = False, db: Session = Depends(get_db)) -> Response:
    """Return raw screenshot or Pillow-annotated detection preview PNG."""
    analysis = repo.get_base_analysis(db, base_id)
    if analysis is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"BaseAnalysis '{base_id}' not found")

    try:
        if raw:
            if not analysis.image_path or not Path(analysis.image_path).exists():
                raise FileNotFoundError("Raw screenshot not found")
            png_bytes = Path(analysis.image_path).read_bytes()
        else:
            png_bytes = render_detection_preview(analysis)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

    return Response(content=png_bytes, media_type="image/png")


@router.post("/analyse", response_model=BaseAnalysis, status_code=status.HTTP_201_CREATED)
async def analyse_base_endpoint(
    town_hall_level: int = Form(13, ge=1, le=17),
    sample_base_name: Optional[str] = Form(None),
    use_vision_llm: bool = Form(False),
    screenshot: Optional[UploadFile] = File(None),
    db: Session = Depends(get_db),
) -> BaseAnalysis:
    """Upload and validate an enemy base screenshot (or pick a sample base) and persist BaseAnalysis."""
    image_bytes: Optional[bytes] = None
    filename: Optional[str] = None

    if screenshot is not None and screenshot.filename:
        image_bytes = await screenshot.read()
        filename = screenshot.filename

    try:
        analysis = analyse_enemy_base(
            town_hall_level=town_hall_level,
            sample_base_name=sample_base_name or None,
            image_bytes=image_bytes,
            filename=filename,
            use_vision_llm=use_vision_llm,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    repo.save_base_analysis(db, analysis)
    return analysis


@router.put("/base/{base_id}/correct", response_model=BaseAnalysis)
def correct_base_detections(
    base_id: str,
    payload: BaseCorrectionRequest,
    db: Session = Depends(get_db),
) -> BaseAnalysis:
    """Apply manual player corrections to detected structures and uncertain observations."""
    existing = repo.get_base_analysis(db, base_id)
    if existing is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"BaseAnalysis '{base_id}' not found")

    max_w = existing.image_dimensions.width
    max_h = existing.image_dimensions.height
    for s in payload.structures:
        if s.x >= max_w or s.y >= max_h:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Structure '{s.name}' coordinates ({s.x}, {s.y}) exceed image bounds {max_w}x{max_h}.",
            )

    existing.structures = payload.structures
    existing.uncertainties = payload.uncertainties
    repo.save_base_analysis(db, existing)
    return existing


@router.get("/sessions", response_model=list[FinalAttackPlan])
def list_battle_sessions(limit: int = 20, db: Session = Depends(get_db)) -> list[FinalAttackPlan]:
    """List persisted War Council attack plan sessions."""
    return repo.list_attack_plans(db, limit=limit)


@router.post("/generate-plan", response_model=BattleSessionResponse, status_code=status.HTTP_201_CREATED)
def generate_battle_plan(
    payload: GeneratePlanRequest,
    db: Session = Depends(get_db),
) -> BattleSessionResponse:
    """Run the 4-agent LangGraph War Council on a persisted BaseAnalysis."""
    base = repo.get_base_analysis(db, payload.base_id)
    if base is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"BaseAnalysis '{payload.base_id}' not found")

    player = repo.get_player(db, payload.player_id)
    if player is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Player '{payload.player_id}' not found")

    profile = repo.to_player_profile(db, player)
    plan, events = execute_war_council(
        db,
        base=base,
        profile=profile,
        army_capacity=payload.army_capacity,
        preferred_strategy=payload.preferred_strategy,
    )
    bp_path = generate_attack_blueprint(base, plan)
    repo.save_attack_plan(db, plan, player_id=payload.player_id, blueprint_path=str(bp_path))
    return BattleSessionResponse(
        session_id=plan.session_id,
        base_analysis=base,
        plan=plan,
        events=events,
        blueprint_path=f"/api/battle/{plan.session_id}/blueprint",
    )


def _load_session_or_404(db: Session, session_id: str) -> tuple[FinalAttackPlan, BaseAnalysis]:
    plan = repo.get_attack_plan_by_session(db, session_id)
    if plan is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Session '{session_id}' not found")
    base = repo.get_base_analysis(db, plan.base_id)
    if base is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"BaseAnalysis '{plan.base_id}' not found")
    return plan, base


@router.get("/{session_id}/blueprint")
def get_attack_blueprint(session_id: str, db: Session = Depends(get_db)) -> Response:
    """Return the OpenCV/Pillow annotated attack blueprint PNG for a War Council session."""
    plan, base = _load_session_or_404(db, session_id)
    try:
        bp_path = generate_attack_blueprint(base, plan)
        repo.save_attack_plan(db, plan, blueprint_path=str(bp_path))
        return Response(content=bp_path.read_bytes(), media_type="image/png")
    except FileNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.get("/{session_id}", response_model=BattleSessionResponse)
def get_battle_session(session_id: str, db: Session = Depends(get_db)) -> BattleSessionResponse:
    """Retrieve a persisted War Council session, its BaseAnalysis, plan, and AgentEvents."""
    plan, base = _load_session_or_404(db, session_id)
    events = repo.list_agent_events(db, session_id)
    return BattleSessionResponse(
        session_id=session_id,
        base_analysis=base,
        plan=plan,
        events=events,
        blueprint_path=f"/api/battle/{session_id}/blueprint",
    )


@router.post("/{session_id}/approve", response_model=BattleSessionResponse)
def approve_battle_plan(session_id: str, db: Session = Depends(get_db)) -> BattleSessionResponse:
    """Mark recommended plan as human-approved (for manual execution)."""
    plan, base = _load_session_or_404(db, session_id)
    plan.approval_status = "approved"
    bp_path = generate_attack_blueprint(base, plan)
    repo.save_attack_plan(db, plan, blueprint_path=str(bp_path))
    repo.add_agent_event(
        db,
        AgentEvent(
            event_id=f"evt_{uuid4().hex[:10]}",
            session_id=session_id,
            agent="System",
            status="approved",
            summary=f"Commander approved {plan.final_recommendation.strategy_name} for manual execution.",
        ),
    )
    return BattleSessionResponse(
        session_id=session_id,
        base_analysis=base,
        plan=plan,
        events=repo.list_agent_events(db, session_id),
        blueprint_path=f"/api/battle/{session_id}/blueprint",
    )


@router.post("/{session_id}/reject", response_model=BattleSessionResponse)
def reject_battle_plan(session_id: str, db: Session = Depends(get_db)) -> BattleSessionResponse:
    """Mark recommended plan as rejected by human commander."""
    plan, base = _load_session_or_404(db, session_id)
    plan.approval_status = "rejected"
    bp_path = generate_attack_blueprint(base, plan)
    repo.save_attack_plan(db, plan, blueprint_path=str(bp_path))
    repo.add_agent_event(
        db,
        AgentEvent(
            event_id=f"evt_{uuid4().hex[:10]}",
            session_id=session_id,
            agent="System",
            status="rejected",
            summary=f"Commander rejected {plan.final_recommendation.strategy_name}.",
        ),
    )
    return BattleSessionResponse(
        session_id=session_id,
        base_analysis=base,
        plan=plan,
        events=repo.list_agent_events(db, session_id),
        blueprint_path=f"/api/battle/{session_id}/blueprint",
    )


@router.post("/{session_id}/revise", response_model=BattleSessionResponse)
def revise_battle_plan(
    session_id: str,
    payload: RevisionRequest | None = None,
    db: Session = Depends(get_db),
) -> BattleSessionResponse:
    """Trigger a bounded human-requested Strategist + Chief Reviewer revision."""
    plan, base = _load_session_or_404(db, session_id)
    note = payload.notes.strip() if payload and payload.notes else "Human requested conservative safeguard revision."

    revised = run_strategist_revision(
        initial=plan.final_recommendation,
        objections=plan.critic_objections or run_critic(plan.final_recommendation, base, []),
        base=base,
    )
    if note:
        revised.execution_steps.append(f"Commander note: {note}")
        revised.reasoning_summary = f"{revised.reasoning_summary} [HUMAN REVISION]: {note}"

    updated_plan = run_chief_reviewer(
        session_id=session_id,
        base=base,
        initial_proposal=plan.initial_proposal,
        objections=plan.critic_objections,
        revised_proposal=revised,
        source_mode=plan.source_mode,
    )
    updated_plan.plan_id = plan.plan_id
    updated_plan.approval_status = "revision_requested"
    bp_path = generate_attack_blueprint(base, updated_plan)
    repo.save_attack_plan(db, updated_plan, blueprint_path=str(bp_path))

    repo.add_agent_event(
        db,
        AgentEvent(
            event_id=f"evt_{uuid4().hex[:10]}",
            session_id=session_id,
            agent="Strategist",
            status="revised",
            summary=f"Applied commander revision: {note}",
        ),
    )
    repo.add_agent_event(
        db,
        AgentEvent(
            event_id=f"evt_{uuid4().hex[:10]}",
            session_id=session_id,
            agent="Chief Reviewer",
            status="completed",
            summary="Validated human-requested revision.",
        ),
    )
    return BattleSessionResponse(
        session_id=session_id,
        base_analysis=base,
        plan=updated_plan,
        events=repo.list_agent_events(db, session_id),
        blueprint_path=f"/api/battle/{session_id}/blueprint",
    )
