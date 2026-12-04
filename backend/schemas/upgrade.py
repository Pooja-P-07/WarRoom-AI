"""Village Progression API request/response schemas."""

from datetime import datetime
from pydantic import BaseModel, Field


class WarScheduleInput(BaseModel):
    war_label: str
    war_start: datetime
    war_end: datetime
    priority: str = "high"


class ProgressionGenerateRequest(BaseModel):
    player_id: str = "demo_player_01"
    town_hall_level: int = Field(default=13, ge=1, le=17)
    gold: int = Field(default=12000000, ge=0)
    elixir: int = Field(default=12000000, ge=0)
    dark_elixir: int = Field(default=250000, ge=0)
    total_builders: int = Field(default=5, ge=1, le=6)
    busy_builders: int = Field(default=1, ge=0, le=6)
    lab_available: bool = True
    heroes_available: dict[str, bool] = Field(default_factory=dict)
    priorities: list[str] = Field(default_factory=lambda: ["offense", "hero", "defense"])
