"""Village Progression API request/response schemas."""

from datetime import datetime
from pydantic import BaseModel, Field

from shared.contracts import UpgradePlan


class WarScheduleItem(BaseModel):
    war_id: str
    war_label: str
    war_start: datetime
    war_end: datetime
    priority: str = "high"


class WarScheduleInput(BaseModel):
    war_label: str = Field(..., min_length=1, max_length=100)
    hours_from_now_start: float = Field(..., ge=0.0, le=720.0)
    duration_hours: float = Field(default=24.0, gt=0.0, le=168.0)
    priority: str = "high"


class ProgressionGenerateRequest(BaseModel):
    player_id: str = "demo_player_01"
    town_hall_level: int = Field(default=13, ge=1, le=17)
    gold: int = Field(default=25000000, ge=0)
    elixir: int = Field(default=25000000, ge=0)
    dark_elixir: int = Field(default=480000, ge=0)
    total_builders: int = Field(default=5, ge=1, le=6)
    busy_builders: int = Field(default=1, ge=0, le=5)
    lab_available: bool = True
    heroes_available: dict[str, bool] = Field(default_factory=dict)
    priorities: list[str] = Field(default_factory=lambda: ["offense", "hero", "defense"])
    avoid_war_hero_conflicts: bool = True


class ProgressionPlanResponse(BaseModel):
    primary_plan: UpgradePlan
    alternative_plan: UpgradePlan
    war_windows: list[WarScheduleItem] = Field(default_factory=list)
    briefing_summary: str
