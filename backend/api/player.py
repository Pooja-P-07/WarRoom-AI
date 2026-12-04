"""Player profile and attack-history API endpoints."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from backend.database import repository as repo
from backend.database.connection import get_db
from backend.schemas.player import (
    AttackHistoryItem,
    PlayerHistoryResponse,
    PlayerInsightsResponse,
    RecordAttackRequest,
)
from backend.services.behaviour_service import compute_player_insights
from backend.services.memory_service import record_attack_with_lesson
from shared.contracts import PlayerProfile

router = APIRouter(prefix="/api/player", tags=["Player"])


@router.get("/{player_id}/profile", response_model=PlayerProfile)
def get_player_profile(player_id: str, db: Session = Depends(get_db)) -> PlayerProfile:
    """Return validated PlayerProfile with computed baseline metrics."""
    player = repo.get_player(db, player_id)
    if player is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Player '{player_id}' not found")
    return repo.to_player_profile(db, player)


@router.get("/{player_id}/history", response_model=PlayerHistoryResponse)
def get_player_history(player_id: str, limit: int = 50, db: Session = Depends(get_db)) -> PlayerHistoryResponse:
    """Return persisted attack history for a player."""
    player = repo.get_player(db, player_id)
    if player is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Player '{player_id}' not found")

    attacks = repo.list_attacks(db, player_id=player_id, limit=limit)
    items = [
        AttackHistoryItem(
            attack_id=a.id,
            player_id=a.player_id,
            base_analysis_id=a.base_analysis_id,
            enemy_th_level=a.enemy_th_level,
            strategy_used=a.strategy_used,
            army_composition=a.army_composition_json or {},
            destruction_pct=a.destruction_pct,
            stars=a.stars,
            base_tags=a.base_tags_json or [],
            outcome_notes=a.outcome_notes,
            recorded_at=a.recorded_at,
        )
        for a in attacks
    ]
    return PlayerHistoryResponse(player_id=player_id, total_count=len(items), attacks=items)


@router.get("/{player_id}/insights", response_model=PlayerInsightsResponse)
def get_player_insights(player_id: str, db: Session = Depends(get_db)) -> PlayerInsightsResponse:
    """Compute and return evidence-backed behaviour insights and strategic memory."""
    player = repo.get_player(db, player_id)
    if player is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Player '{player_id}' not found")
    return compute_player_insights(db, player_id)


@router.post("/{player_id}/record-attack", response_model=AttackHistoryItem, status_code=status.HTTP_201_CREATED)
def record_attack(
    player_id: str,
    payload: RecordAttackRequest,
    db: Session = Depends(get_db),
) -> AttackHistoryItem:
    """Persist a new attack record, extract strategic memory lesson, and recompute insights."""
    player = repo.get_player(db, player_id)
    if player is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Player '{player_id}' not found")

    atk = record_attack_with_lesson(db, player_id=player_id, payload=payload)
    compute_player_insights(db, player_id)
    return AttackHistoryItem(
        attack_id=atk.id,
        player_id=atk.player_id,
        base_analysis_id=atk.base_analysis_id,
        enemy_th_level=atk.enemy_th_level,
        strategy_used=atk.strategy_used,
        army_composition=atk.army_composition_json or {},
        destruction_pct=atk.destruction_pct,
        stars=atk.stars,
        base_tags=atk.base_tags_json or [],
        outcome_notes=atk.outcome_notes,
        recorded_at=atk.recorded_at,
    )
