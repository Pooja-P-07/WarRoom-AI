"""Canonical Pydantic data contracts shared across backend, agents, and frontend."""

from datetime import datetime, timezone
from typing import Any, Literal, Optional
from pydantic import BaseModel, Field


def utc_now() -> datetime:
    """Return timezone-aware UTC timestamp."""
    return datetime.now(timezone.utc)


# ---------------------------------------------------------------------------
# System / Health Contracts
# ---------------------------------------------------------------------------

class HealthResponse(BaseModel):
    status: Literal["ok", "degraded"]
    service: str = "warroom-ai-backend"
    database: Literal["connected", "error"]
    demo_mode: bool = True
    timestamp: datetime = Field(default_factory=utc_now)


class SystemStatusResponse(BaseModel):
    service: str = "WARROOM AI"
    version: str = "0.1.0"
    phase: str = "Phase 1 — Foundation"
    demo_mode: bool = True
    llm_configured: bool = False
    coc_api_configured: bool = False
    database_tables: list[str] = Field(default_factory=list)
    active_sessions: int = 0
    timestamp: datetime = Field(default_factory=utc_now)


# ---------------------------------------------------------------------------
# Feature 1: Enemy Base Intelligence
# ---------------------------------------------------------------------------

class ImageDimensions(BaseModel):
    width: int = Field(..., gt=0)
    height: int = Field(..., gt=0)


class DetectedStructure(BaseModel):
    structure_id: str
    name: str
    category: Literal["defense", "core", "resource", "trap_suspect", "unknown"] = "defense"
    x: int = Field(..., ge=0, description="Pixel X coordinate on the uploaded base screenshot")
    y: int = Field(..., ge=0, description="Pixel Y coordinate on the uploaded base screenshot")
    confidence: float = Field(..., ge=0.0, le=1.0)
    level_estimate: Optional[int] = Field(default=None, ge=1)
    user_corrected: bool = False


class ThreatZone(BaseModel):
    zone_id: str
    label: str
    severity: Literal["low", "medium", "high", "critical"]
    center_x: int = Field(..., ge=0)
    center_y: int = Field(..., ge=0)
    radius: int = Field(default=60, gt=0)
    reason: str


class UncertainObservation(BaseModel):
    observation_id: str
    description: str
    x: Optional[int] = Field(default=None, ge=0)
    y: Optional[int] = Field(default=None, ge=0)
    suggested_label: Optional[str] = None
    resolved: bool = False


class BaseAnalysis(BaseModel):
    base_id: str
    town_hall_level: int = Field(..., ge=1, le=17)
    structures: list[DetectedStructure] = Field(default_factory=list)
    threats: list[ThreatZone] = Field(default_factory=list)
    uncertainties: list[UncertainObservation] = Field(default_factory=list)
    image_dimensions: ImageDimensions
    base_characteristics: list[str] = Field(default_factory=list)
    opportunities: list[str] = Field(default_factory=list)
    source_mode: Literal["sample_fixture", "vision_llm", "manual"] = "sample_fixture"
    image_path: Optional[str] = None
    created_at: datetime = Field(default_factory=utc_now)


# ---------------------------------------------------------------------------
# Feature 4: Player Behaviour Intelligence
# ---------------------------------------------------------------------------

class PerformanceMetrics(BaseModel):
    total_attacks: int = Field(default=0, ge=0)
    avg_destruction_pct: float = Field(default=0.0, ge=0.0, le=100.0)
    avg_stars: float = Field(default=0.0, ge=0.0, le=3.0)
    three_star_rate: float = Field(default=0.0, ge=0.0, le=1.0)
    strategy_stats: dict[str, dict[str, float]] = Field(default_factory=dict)


class PlayerProfile(BaseModel):
    player_id: str
    player_tag: Optional[str] = None
    player_name: str = "Chief"
    town_hall_level: int = Field(default=13, ge=1, le=17)
    attack_count: int = Field(default=0, ge=0)
    preferred_strategies: list[str] = Field(default_factory=list)
    strengths: list[str] = Field(default_factory=list)
    weaknesses: list[str] = Field(default_factory=list)
    performance_metrics: PerformanceMetrics = Field(default_factory=PerformanceMetrics)
    confidence: Literal["low", "medium", "high"] = "low"
    data_source: Literal["sample_fixture", "manual", "coc_api"] = "sample_fixture"


# ---------------------------------------------------------------------------
# Feature 2 & 7: Multi-Agent War Council & Live Events
# ---------------------------------------------------------------------------

class AttackProposal(BaseModel):
    strategy_name: str
    army_composition: dict[str, int] = Field(default_factory=dict)
    spells: dict[str, int] = Field(default_factory=dict)
    entry_point: str
    entry_coords: Optional[tuple[int, int]] = None
    funnel_plan: list[str] = Field(default_factory=list)
    spell_plan: list[str] = Field(default_factory=list)
    execution_steps: list[str] = Field(default_factory=list)
    risks: list[str] = Field(default_factory=list)
    reasoning_summary: str


class CriticObjection(BaseModel):
    objection_id: str
    severity: Literal["low", "medium", "high", "critical"]
    category: str
    issue: str
    evidence: str
    suggested_fix: str


class AgentEvent(BaseModel):
    event_id: str
    session_id: str
    agent: Literal["Scout", "Strategist", "Critic", "Chief Reviewer", "System"]
    status: Literal["started", "completed", "objection", "revised", "paused", "resumed", "approved", "rejected", "error"]
    summary: str
    payload: Optional[dict[str, Any]] = None
    timestamp: datetime = Field(default_factory=utc_now)


class FinalAttackPlan(BaseModel):
    plan_id: str
    session_id: str
    base_id: str
    initial_proposal: AttackProposal
    critic_objections: list[CriticObjection] = Field(default_factory=list)
    revised_proposal: Optional[AttackProposal] = None
    final_recommendation: AttackProposal
    unresolved_risks: list[str] = Field(default_factory=list)
    decision_explanation: str = ""
    approval_status: Literal["pending", "approved", "rejected", "revision_requested"] = "pending"
    source_mode: Literal["sample_fixture", "llm_generated"] = "sample_fixture"
    created_at: datetime = Field(default_factory=utc_now)


# ---------------------------------------------------------------------------
# Feature 6: Village Progression & Upgrade Command Centre
# ---------------------------------------------------------------------------

class UpgradeTaskItem(BaseModel):
    task_id: str
    target_name: str
    category: Literal["hero", "offense", "defense", "lab", "resource"]
    current_level: int = Field(..., ge=0)
    target_level: int = Field(..., ge=1)
    resource_type: Literal["gold", "elixir", "dark_elixir"]
    cost: int = Field(..., ge=0)
    duration_hours: float = Field(..., gt=0)
    priority_score: float = Field(default=0.0)
    builder_slot: Optional[int] = Field(default=None, ge=1)
    start_hour: float = Field(default=0.0, ge=0.0)
    end_hour: float = Field(default=0.0, ge=0.0)
    war_conflict: bool = False
    notes: Optional[str] = None


class WarConflict(BaseModel):
    war_id: str
    war_start: datetime
    affected_target: str
    conflict_reason: str
    severity: Literal["warning", "blocking"] = "warning"


class UpgradePlan(BaseModel):
    player_id: str
    town_hall_level: int = Field(..., ge=1, le=17)
    tasks: list[UpgradeTaskItem] = Field(default_factory=list)
    builder_schedule: dict[str, list[str]] = Field(default_factory=dict)
    resource_constraints: dict[str, int] = Field(default_factory=dict)
    war_conflicts: list[WarConflict] = Field(default_factory=list)
    recommendations: list[str] = Field(default_factory=list)
    source_mode: Literal["deterministic_sample", "deterministic_with_llm_briefing"] = "deterministic_sample"
    created_at: datetime = Field(default_factory=utc_now)
