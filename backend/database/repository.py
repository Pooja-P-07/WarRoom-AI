"""CRUD repository layer keeping database operations separate from API routes."""

from datetime import datetime, timezone
from typing import Optional
from uuid import uuid4

from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from backend.database.models import (
    AgentEventRecord,
    Attack,
    AttackPlanRecord,
    BaseAnalysisRecord,
    MemoryRecord,
    Player,
    PlayerMetric,
    UpgradeTask,
    WarSchedule,
)
from shared.contracts import (
    AgentEvent,
    AttackProposal,
    BaseAnalysis,
    CriticObjection,
    DetectedStructure,
    FinalAttackPlan,
    ImageDimensions,
    PerformanceMetrics,
    PlayerProfile,
    ThreatZone,
    UncertainObservation,
    UpgradeTaskItem,
)


def new_id(prefix: str) -> str:
    """Generate a compact readable identifier."""
    return f"{prefix}_{uuid4().hex[:10]}"


# ---------------------------------------------------------------------------
# Players & Metrics
# ---------------------------------------------------------------------------

def get_player(db: Session, player_id: str) -> Optional[Player]:
    return db.get(Player, player_id)


def list_players(db: Session) -> list[Player]:
    return list(db.scalars(select(Player).order_by(Player.created_at)).all())


def upsert_player(
    db: Session,
    *,
    player_id: str,
    name: str = "Chief",
    town_hall_level: int = 13,
    player_tag: Optional[str] = None,
    army_capacity: int = 300,
    troops: Optional[dict] = None,
    heroes: Optional[dict] = None,
    spells: Optional[dict] = None,
    preferred_strategies: Optional[list[str]] = None,
    data_source: str = "manual",
) -> Player:
    player = db.get(Player, player_id)
    if player is None:
        player = Player(
            id=player_id,
            player_tag=player_tag,
            name=name,
            town_hall_level=town_hall_level,
            army_capacity=army_capacity,
            troops_json=troops or {},
            heroes_json=heroes or {},
            spells_json=spells or {},
            preferred_strategies_json=preferred_strategies or [],
            data_source=data_source,
        )
        db.add(player)
    else:
        player.name = name
        player.town_hall_level = town_hall_level
        if player_tag is not None:
            player.player_tag = player_tag
        player.army_capacity = army_capacity
        if troops is not None:
            player.troops_json = troops
        if heroes is not None:
            player.heroes_json = heroes
        if spells is not None:
            player.spells_json = spells
        if preferred_strategies is not None:
            player.preferred_strategies_json = preferred_strategies
        player.data_source = data_source
    db.commit()
    db.refresh(player)
    return player


def recompute_basic_metrics(db: Session, player_id: str) -> PlayerMetric:
    """Compute baseline statistical metrics from persisted attack records."""
    attacks = list_attacks(db, player_id=player_id, limit=500)
    total = len(attacks)
    if total == 0:
        avg_dest = 0.0
        avg_stars = 0.0
        three_star_rate = 0.0
        strat_stats: dict[str, dict[str, float]] = {}
        confidence = "low"
    else:
        avg_dest = round(sum(a.destruction_pct for a in attacks) / total, 2)
        avg_stars = round(sum(a.stars for a in attacks) / total, 2)
        three_star_rate = round(sum(1 for a in attacks if a.stars == 3) / total, 3)

        grouped: dict[str, list[Attack]] = {}
        for atk in attacks:
            grouped.setdefault(atk.strategy_used, []).append(atk)

        strat_stats = {}
        for strat, items in grouped.items():
            cnt = len(items)
            strat_stats[strat] = {
                "count": float(cnt),
                "avg_destruction_pct": round(sum(i.destruction_pct for i in items) / cnt, 2),
                "three_star_rate": round(sum(1 for i in items if i.stars == 3) / cnt, 3),
            }
        confidence = "high" if total >= 10 else ("medium" if total >= 5 else "low")

    metric = db.scalar(select(PlayerMetric).where(PlayerMetric.player_id == player_id))
    if metric is None:
        metric = PlayerMetric(player_id=player_id)
        db.add(metric)

    metric.total_attacks = total
    metric.avg_destruction_pct = avg_dest
    metric.avg_stars = avg_stars
    metric.three_star_rate = three_star_rate
    metric.strategy_stats_json = strat_stats
    metric.confidence = confidence
    db.commit()
    db.refresh(metric)
    return metric


def to_player_profile(db: Session, player: Player) -> PlayerProfile:
    metric = player.metrics or recompute_basic_metrics(db, player.id)
    perf = PerformanceMetrics(
        total_attacks=metric.total_attacks,
        avg_destruction_pct=metric.avg_destruction_pct,
        avg_stars=metric.avg_stars,
        three_star_rate=metric.three_star_rate,
        strategy_stats=metric.strategy_stats_json or {},
    )
    return PlayerProfile(
        player_id=player.id,
        player_tag=player.player_tag,
        player_name=player.name,
        town_hall_level=player.town_hall_level,
        attack_count=metric.total_attacks,
        preferred_strategies=player.preferred_strategies_json or [],
        strengths=metric.strengths_json or [],
        weaknesses=metric.weaknesses_json or [],
        performance_metrics=perf,
        confidence=metric.confidence if metric.confidence in ("low", "medium", "high") else "low",
        data_source=player.data_source if player.data_source in ("sample_fixture", "manual", "coc_api") else "manual",
    )


# ---------------------------------------------------------------------------
# Attacks
# ---------------------------------------------------------------------------

def create_attack(
    db: Session,
    *,
    player_id: str,
    enemy_th_level: int,
    strategy_used: str,
    destruction_pct: float,
    stars: int,
    army_composition: Optional[dict] = None,
    base_tags: Optional[list[str]] = None,
    outcome_notes: Optional[str] = None,
    base_analysis_id: Optional[str] = None,
    attack_id: Optional[str] = None,
) -> Attack:
    atk_id = attack_id or new_id("atk")
    existing = db.get(Attack, atk_id)
    if existing is not None:
        return existing

    atk = Attack(
        id=atk_id,
        player_id=player_id,
        base_analysis_id=base_analysis_id,
        enemy_th_level=enemy_th_level,
        strategy_used=strategy_used,
        army_composition_json=army_composition or {},
        destruction_pct=destruction_pct,
        stars=stars,
        base_tags_json=base_tags or [],
        outcome_notes=outcome_notes,
    )
    db.add(atk)
    db.commit()
    db.refresh(atk)
    recompute_basic_metrics(db, player_id)
    return atk


def list_attacks(db: Session, player_id: str, limit: int = 50) -> list[Attack]:
    stmt = (
        select(Attack)
        .where(Attack.player_id == player_id)
        .order_by(desc(Attack.recorded_at))
        .limit(limit)
    )
    return list(db.scalars(stmt).all())


# ---------------------------------------------------------------------------
# Base Analyses
# ---------------------------------------------------------------------------

def save_base_analysis(db: Session, analysis: BaseAnalysis) -> BaseAnalysisRecord:
    record = db.get(BaseAnalysisRecord, analysis.base_id)
    if record is None:
        record = BaseAnalysisRecord(id=analysis.base_id, town_hall_level=analysis.town_hall_level)
        db.add(record)

    record.town_hall_level = analysis.town_hall_level
    record.image_path = analysis.image_path
    record.image_width = analysis.image_dimensions.width
    record.image_height = analysis.image_dimensions.height
    record.structures_json = [s.model_dump() for s in analysis.structures]
    record.threats_json = [t.model_dump() for t in analysis.threats]
    record.uncertainties_json = [u.model_dump() for u in analysis.uncertainties]
    record.characteristics_json = analysis.base_characteristics
    record.opportunities_json = analysis.opportunities
    record.source_mode = analysis.source_mode
    db.commit()
    db.refresh(record)
    return record


def get_base_analysis(db: Session, base_id: str) -> Optional[BaseAnalysis]:
    record = db.get(BaseAnalysisRecord, base_id)
    if record is None:
        return None
    return BaseAnalysis(
        base_id=record.id,
        town_hall_level=record.town_hall_level,
        structures=[DetectedStructure(**s) for s in (record.structures_json or [])],
        threats=[ThreatZone(**t) for t in (record.threats_json or [])],
        uncertainties=[UncertainObservation(**u) for u in (record.uncertainties_json or [])],
        image_dimensions=ImageDimensions(width=record.image_width, height=record.image_height),
        base_characteristics=record.characteristics_json or [],
        opportunities=record.opportunities_json or [],
        source_mode=record.source_mode,
        image_path=record.image_path,
        created_at=record.created_at,
    )


def list_base_analyses(db: Session, limit: int = 20) -> list[BaseAnalysis]:
    records = list(
        db.scalars(select(BaseAnalysisRecord).order_by(desc(BaseAnalysisRecord.created_at)).limit(limit)).all()
    )
    return [get_base_analysis(db, r.id) for r in records if r is not None]


# ---------------------------------------------------------------------------
# Attack Plans & Agent Events
# ---------------------------------------------------------------------------

def save_attack_plan(
    db: Session,
    plan: FinalAttackPlan,
    player_id: Optional[str] = None,
    blueprint_path: Optional[str] = None,
) -> AttackPlanRecord:
    record = db.scalar(select(AttackPlanRecord).where(AttackPlanRecord.session_id == plan.session_id))
    if record is None:
        record = AttackPlanRecord(
            id=plan.plan_id,
            session_id=plan.session_id,
            player_id=player_id,
            base_analysis_id=plan.base_id,
        )
        db.add(record)

    record.initial_proposal_json = plan.initial_proposal.model_dump()
    record.critic_objections_json = [o.model_dump() for o in plan.critic_objections]
    record.revised_proposal_json = plan.revised_proposal.model_dump() if plan.revised_proposal else None
    record.final_recommendation_json = plan.final_recommendation.model_dump()
    record.unresolved_risks_json = plan.unresolved_risks
    record.decision_explanation = plan.decision_explanation
    record.approval_status = plan.approval_status
    record.source_mode = plan.source_mode
    if blueprint_path is not None:
        record.blueprint_path = blueprint_path
    db.commit()
    db.refresh(record)
    return record


def get_attack_plan_by_session(db: Session, session_id: str) -> Optional[FinalAttackPlan]:
    record = db.scalar(select(AttackPlanRecord).where(AttackPlanRecord.session_id == session_id))
    if record is None:
        return None
    return FinalAttackPlan(
        plan_id=record.id,
        session_id=record.session_id,
        base_id=record.base_analysis_id,
        initial_proposal=AttackProposal(**record.initial_proposal_json),
        critic_objections=[CriticObjection(**o) for o in (record.critic_objections_json or [])],
        revised_proposal=AttackProposal(**record.revised_proposal_json) if record.revised_proposal_json else None,
        final_recommendation=AttackProposal(**record.final_recommendation_json),
        unresolved_risks=record.unresolved_risks_json or [],
        decision_explanation=record.decision_explanation,
        approval_status=record.approval_status,
        source_mode=record.source_mode,
        created_at=record.created_at,
    )


def list_attack_plans(db: Session, limit: int = 20) -> list[FinalAttackPlan]:
    records = list(
        db.scalars(select(AttackPlanRecord).order_by(desc(AttackPlanRecord.created_at)).limit(limit)).all()
    )
    plans = []
    for r in records:
        loaded = get_attack_plan_by_session(db, r.session_id)
        if loaded is not None:
            plans.append(loaded)
    return plans


def add_agent_event(db: Session, event: AgentEvent) -> AgentEventRecord:
    existing = db.get(AgentEventRecord, event.event_id)
    if existing is not None:
        return existing
    record = AgentEventRecord(
        id=event.event_id,
        session_id=event.session_id,
        agent=event.agent,
        status=event.status,
        summary=event.summary,
        payload_json=event.payload,
        timestamp=event.timestamp,
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return record


def list_agent_events(db: Session, session_id: str) -> list[AgentEvent]:
    records = list(
        db.scalars(
            select(AgentEventRecord)
            .where(AgentEventRecord.session_id == session_id)
            .order_by(AgentEventRecord.timestamp)
        ).all()
    )
    return [
        AgentEvent(
            event_id=r.id,
            session_id=r.session_id,
            agent=r.agent,
            status=r.status,
            summary=r.summary,
            payload=r.payload_json,
            timestamp=r.timestamp,
        )
        for r in records
    ]


# ---------------------------------------------------------------------------
# Upgrades, Wars & Strategic Memory
# ---------------------------------------------------------------------------

def replace_upgrade_tasks(db: Session, player_id: str, tasks: list[UpgradeTaskItem]) -> list[UpgradeTask]:
    db.query(UpgradeTask).filter(UpgradeTask.player_id == player_id).delete()
    created: list[UpgradeTask] = []
    for item in tasks:
        row = UpgradeTask(
            id=item.task_id,
            player_id=player_id,
            target_name=item.target_name,
            category=item.category,
            current_level=item.current_level,
            target_level=item.target_level,
            resource_type=item.resource_type,
            cost=item.cost,
            duration_hours=item.duration_hours,
            builder_slot=item.builder_slot,
            start_hour=item.start_hour,
            end_hour=item.end_hour,
            war_conflict=item.war_conflict,
            status="planned",
        )
        db.add(row)
        created.append(row)
    db.commit()
    return created


def list_upgrade_tasks(db: Session, player_id: str) -> list[UpgradeTask]:
    return list(
        db.scalars(select(UpgradeTask).where(UpgradeTask.player_id == player_id).order_by(UpgradeTask.start_hour)).all()
    )


def create_war_schedule(
    db: Session,
    *,
    war_id: str,
    player_id: str,
    war_label: str,
    war_start: datetime,
    war_end: datetime,
    priority: str = "high",
) -> WarSchedule:
    existing = db.get(WarSchedule, war_id)
    if existing is not None:
        return existing
    row = WarSchedule(
        id=war_id,
        player_id=player_id,
        war_label=war_label,
        war_start=war_start,
        war_end=war_end,
        priority=priority,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def list_war_schedules(db: Session, player_id: str) -> list[WarSchedule]:
    return list(
        db.scalars(select(WarSchedule).where(WarSchedule.player_id == player_id).order_by(WarSchedule.war_start)).all()
    )


def create_memory_record(
    db: Session,
    *,
    player_id: str,
    strategy_name: str,
    base_tags: list[str],
    outcome_type: str,
    lesson_summary: str,
    warning_flag: Optional[str] = None,
    attack_id: Optional[str] = None,
    memory_id: Optional[str] = None,
) -> MemoryRecord:
    mem_id = memory_id or new_id("mem")
    existing = db.get(MemoryRecord, mem_id)
    if existing is not None:
        return existing
    row = MemoryRecord(
        id=mem_id,
        player_id=player_id,
        attack_id=attack_id,
        strategy_name=strategy_name,
        base_tags_json=base_tags,
        outcome_type=outcome_type,
        lesson_summary=lesson_summary,
        warning_flag=warning_flag,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def list_memory_records(db: Session, player_id: str, limit: int = 25) -> list[MemoryRecord]:
    return list(
        db.scalars(
            select(MemoryRecord)
            .where(MemoryRecord.player_id == player_id)
            .order_by(desc(MemoryRecord.created_at))
            .limit(limit)
        ).all()
    )
