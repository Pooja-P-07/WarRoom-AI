"""SQLAlchemy ORM models for all 9 WARROOM AI tables."""

from datetime import datetime, timezone
from typing import Optional
from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.database.connection import Base


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class Player(Base):
    __tablename__ = "players"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    player_tag: Mapped[Optional[str]] = mapped_column(String(32), unique=True, nullable=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False, default="Chief")
    town_hall_level: Mapped[int] = mapped_column(Integer, nullable=False, default=13)
    army_capacity: Mapped[int] = mapped_column(Integer, nullable=False, default=300)
    troops_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    heroes_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    spells_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    preferred_strategies_json: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    data_source: Mapped[str] = mapped_column(String(32), nullable=False, default="sample_fixture")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)

    attacks: Mapped[list["Attack"]] = relationship(back_populates="player", cascade="all, delete-orphan")
    metrics: Mapped[Optional["PlayerMetric"]] = relationship(
        back_populates="player", uselist=False, cascade="all, delete-orphan"
    )
    upgrade_tasks: Mapped[list["UpgradeTask"]] = relationship(back_populates="player", cascade="all, delete-orphan")
    war_schedules: Mapped[list["WarSchedule"]] = relationship(back_populates="player", cascade="all, delete-orphan")
    memory_records: Mapped[list["MemoryRecord"]] = relationship(back_populates="player", cascade="all, delete-orphan")


class Attack(Base):
    __tablename__ = "attacks"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    player_id: Mapped[str] = mapped_column(ForeignKey("players.id", ondelete="CASCADE"), nullable=False, index=True)
    base_analysis_id: Mapped[Optional[str]] = mapped_column(
        ForeignKey("base_analyses.id", ondelete="SET NULL"), nullable=True
    )
    enemy_th_level: Mapped[int] = mapped_column(Integer, nullable=False, default=13)
    strategy_used: Mapped[str] = mapped_column(String(100), nullable=False)
    army_composition_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    destruction_pct: Mapped[float] = mapped_column(Float, nullable=False)
    stars: Mapped[int] = mapped_column(Integer, nullable=False)
    base_tags_json: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    outcome_notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    player: Mapped["Player"] = relationship(back_populates="attacks")


class PlayerMetric(Base):
    __tablename__ = "player_metrics"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    player_id: Mapped[str] = mapped_column(
        ForeignKey("players.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    total_attacks: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    avg_destruction_pct: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    avg_stars: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    three_star_rate: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    strengths_json: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    weaknesses_json: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    strategy_stats_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    confidence: Mapped[str] = mapped_column(String(16), nullable=False, default="low")
    computed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)

    player: Mapped["Player"] = relationship(back_populates="metrics")


class BaseAnalysisRecord(Base):
    __tablename__ = "base_analyses"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    town_hall_level: Mapped[int] = mapped_column(Integer, nullable=False)
    image_path: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    image_width: Mapped[int] = mapped_column(Integer, nullable=False, default=1280)
    image_height: Mapped[int] = mapped_column(Integer, nullable=False, default=720)
    structures_json: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    threats_json: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    uncertainties_json: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    characteristics_json: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    opportunities_json: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    source_mode: Mapped[str] = mapped_column(String(32), nullable=False, default="sample_fixture")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    attack_plans: Mapped[list["AttackPlanRecord"]] = relationship(
        back_populates="base_analysis", cascade="all, delete-orphan"
    )


class AttackPlanRecord(Base):
    __tablename__ = "attack_plans"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    session_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    player_id: Mapped[Optional[str]] = mapped_column(
        ForeignKey("players.id", ondelete="SET NULL"), nullable=True
    )
    base_analysis_id: Mapped[str] = mapped_column(
        ForeignKey("base_analyses.id", ondelete="CASCADE"), nullable=False
    )
    initial_proposal_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    critic_objections_json: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    revised_proposal_json: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    final_recommendation_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    unresolved_risks_json: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    decision_explanation: Mapped[str] = mapped_column(Text, nullable=False, default="")
    approval_status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")
    blueprint_path: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    source_mode: Mapped[str] = mapped_column(String(32), nullable=False, default="sample_fixture")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)

    base_analysis: Mapped["BaseAnalysisRecord"] = relationship(back_populates="attack_plans")
    agent_events: Mapped[list["AgentEventRecord"]] = relationship(
        back_populates="attack_plan", cascade="all, delete-orphan"
    )


class AgentEventRecord(Base):
    __tablename__ = "agent_events"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    session_id: Mapped[str] = mapped_column(
        ForeignKey("attack_plans.session_id", ondelete="CASCADE"), nullable=False, index=True
    )
    agent: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    payload_json: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    attack_plan: Mapped["AttackPlanRecord"] = relationship(back_populates="agent_events")


class UpgradeTask(Base):
    __tablename__ = "upgrade_tasks"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    player_id: Mapped[str] = mapped_column(ForeignKey("players.id", ondelete="CASCADE"), nullable=False, index=True)
    target_name: Mapped[str] = mapped_column(String(100), nullable=False)
    category: Mapped[str] = mapped_column(String(32), nullable=False)
    current_level: Mapped[int] = mapped_column(Integer, nullable=False)
    target_level: Mapped[int] = mapped_column(Integer, nullable=False)
    resource_type: Mapped[str] = mapped_column(String(32), nullable=False)
    cost: Mapped[int] = mapped_column(Integer, nullable=False)
    duration_hours: Mapped[float] = mapped_column(Float, nullable=False)
    builder_slot: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    start_hour: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    end_hour: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    war_conflict: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="planned")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    player: Mapped["Player"] = relationship(back_populates="upgrade_tasks")


class WarSchedule(Base):
    __tablename__ = "war_schedules"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    player_id: Mapped[str] = mapped_column(ForeignKey("players.id", ondelete="CASCADE"), nullable=False, index=True)
    war_label: Mapped[str] = mapped_column(String(100), nullable=False)
    war_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    war_end: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    priority: Mapped[str] = mapped_column(String(16), nullable=False, default="high")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    player: Mapped["Player"] = relationship(back_populates="war_schedules")


class MemoryRecord(Base):
    __tablename__ = "memory_records"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    player_id: Mapped[str] = mapped_column(ForeignKey("players.id", ondelete="CASCADE"), nullable=False, index=True)
    attack_id: Mapped[Optional[str]] = mapped_column(
        ForeignKey("attacks.id", ondelete="SET NULL"), nullable=True
    )
    strategy_name: Mapped[str] = mapped_column(String(100), nullable=False)
    base_tags_json: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    outcome_type: Mapped[str] = mapped_column(String(16), nullable=False)  # success | failure | partial
    lesson_summary: Mapped[str] = mapped_column(Text, nullable=False)
    warning_flag: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    player: Mapped["Player"] = relationship(back_populates="memory_records")
