"""Battle API request/response schemas extending shared contracts."""

from typing import Optional
from pydantic import BaseModel, Field

from shared.contracts import (
    AgentEvent,
    BaseAnalysis,
    DetectedStructure,
    FinalAttackPlan,
    UncertainObservation,
)


class BaseCorrectionRequest(BaseModel):
    structures: list[DetectedStructure] = Field(default_factory=list)
    uncertainties: list[UncertainObservation] = Field(default_factory=list)


class GeneratePlanRequest(BaseModel):
    base_id: str
    player_id: str = "demo_player_01"
    preferred_strategy: Optional[str] = None
    army_capacity: int = Field(default=300, ge=20, le=400)


class BattleSessionResponse(BaseModel):
    session_id: str
    base_analysis: BaseAnalysis
    plan: Optional[FinalAttackPlan] = None
    events: list[AgentEvent] = Field(default_factory=list)
    blueprint_path: Optional[str] = None
