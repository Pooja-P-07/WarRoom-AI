"""Player API request/response schemas extending shared contracts."""

from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field

from shared.contracts import PlayerProfile


class AttackHistoryItem(BaseModel):
    attack_id: str
    player_id: str
    base_analysis_id: Optional[str] = None
    enemy_th_level: int = Field(..., ge=1, le=17)
    strategy_used: str
    army_composition: dict[str, int] = Field(default_factory=dict)
    destruction_pct: float = Field(..., ge=0.0, le=100.0)
    stars: int = Field(..., ge=0, le=3)
    base_tags: list[str] = Field(default_factory=list)
    outcome_notes: Optional[str] = None
    recorded_at: datetime


class RecordAttackRequest(BaseModel):
    enemy_th_level: int = Field(default=13, ge=1, le=17)
    strategy_used: str = Field(..., min_length=1, max_length=100)
    army_composition: dict[str, int] = Field(default_factory=dict)
    destruction_pct: float = Field(..., ge=0.0, le=100.0)
    stars: int = Field(..., ge=0, le=3)
    base_tags: list[str] = Field(default_factory=list)
    outcome_notes: Optional[str] = None
    base_analysis_id: Optional[str] = None


class PlayerHistoryResponse(BaseModel):
    player_id: str
    total_count: int
    attacks: list[AttackHistoryItem] = Field(default_factory=list)


class MemoryLessonItem(BaseModel):
    memory_id: str
    strategy_name: str
    base_tags: list[str] = Field(default_factory=list)
    outcome_type: str
    lesson_summary: str
    warning_flag: Optional[str] = None


class PlayerInsightsResponse(BaseModel):
    profile: PlayerProfile
    recent_trend: str = "insufficient_data"
    category_performance: dict[str, dict[str, float]] = Field(default_factory=dict)
    recent_lessons: list[str] = Field(default_factory=list)
    memory_records: list[MemoryLessonItem] = Field(default_factory=list)
    recommended_strategies: list[str] = Field(default_factory=list)
    data_quality_note: str = ""
