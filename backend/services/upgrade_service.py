"""Deterministic Village Progression & War-Aware Upgrade Scheduling service."""

import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from sqlalchemy.orm import Session

from backend.agents.llm_client import call_structured_llm
from backend.database import repository as repo
from backend.schemas.upgrade import (
    ProgressionGenerateRequest,
    ProgressionPlanResponse,
    WarScheduleItem,
)
from shared.contracts import UpgradePlan, UpgradeTaskItem, WarConflict

logger = logging.getLogger("warroom.progression")

PROJECT_ROOT = Path(__file__).resolve().parents[2]
UPGRADE_CATALOG_PATH = PROJECT_ROOT / "data" / "game_data" / "upgrades_th13.json"


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def load_upgrade_catalog() -> list[dict]:
    """Load deterministic upgrade costs, durations, and prerequisites from local game data."""
    if not UPGRADE_CATALOG_PATH.exists():
        return []
    with UPGRADE_CATALOG_PATH.open("r", encoding="utf-8") as f:
        return json.load(f).get("upgrades", [])


def _overlaps(a_start: float, a_end: float, b_start: float, b_end: float) -> bool:
    return max(a_start, b_start) < min(a_end, b_end)


def _schedule_tasks(
    *,
    player_id: str,
    req: ProgressionGenerateRequest,
    catalog: list[dict],
    war_windows_hours: list[tuple[str, datetime, float, float, str]],
    avoid_war_conflicts: bool,
) -> UpgradePlan:
    """Deterministically pack affordable upgrades into available builder/lab slots."""
    available_builders = max(1, req.total_builders - min(req.busy_builders, req.total_builders - 1))
    builder_free_at: dict[int, float] = {slot: 0.0 for slot in range(1, available_builders + 1)}
    lab_free_at = 0.0 if req.lab_available else 48.0

    remaining_res = {
        "gold": req.gold,
        "elixir": req.elixir,
        "dark_elixir": req.dark_elixir,
    }

    priority_rank = {cat: idx for idx, cat in enumerate(req.priorities)}

    eligible = [
        item
        for item in catalog
        if item.get("prerequisite_th", 1) <= req.town_hall_level
        and req.heroes_available.get(item["target_name"], True)
    ]

    # Sort deterministically by user priority category, then war sensitivity (if avoiding wars), then cost efficiency
    eligible.sort(
        key=lambda x: (
            priority_rank.get(x["category"], 99),
            1 if (avoid_war_conflicts and x.get("war_sensitive", False)) else 0,
            x["duration_hours"],
        )
    )

    scheduled_tasks: list[UpgradeTaskItem] = []
    war_conflicts: list[WarConflict] = []
    builder_schedule: dict[str, list[str]] = {f"Builder {i}": [] for i in range(1, available_builders + 1)}
    builder_schedule["Laboratory"] = []
    skipped_unaffordable: list[str] = []

    for idx, item in enumerate(eligible):
        res_type = item["resource_type"]
        cost = int(item["cost"])
        duration = float(item["duration_hours"])

        if remaining_res.get(res_type, 0) < cost:
            skipped_unaffordable.append(f"{item['target_name']} ({cost:,} {res_type.replace('_', ' ')})")
            continue

        remaining_res[res_type] -= cost
        is_lab = item["category"] == "lab"
        is_war_sensitive = bool(item.get("war_sensitive", False))

        if is_lab:
            start_h = lab_free_at
            end_h = start_h + duration
            lab_free_at = end_h
            slot = None
        else:
            # Pick earliest-free builder slot
            slot = min(builder_free_at, key=lambda s: builder_free_at[s])
            start_h = builder_free_at[slot]
            end_h = start_h + duration

            # War-safe mode: defer war-sensitive hero upgrades until after conflicting war windows
            if avoid_war_conflicts and is_war_sensitive:
                for _w_id, _w_dt, w_start_h, w_end_h, _prio in war_windows_hours:
                    if _overlaps(start_h, end_h, w_start_h, w_end_h):
                        start_h = max(start_h, w_end_h)
                        end_h = start_h + duration

            builder_free_at[slot] = end_h

        # Detect any remaining war conflict on the resulting interval
        has_conflict = False
        if is_war_sensitive:
            for w_id, w_dt, w_start_h, w_end_h, w_prio in war_windows_hours:
                if _overlaps(start_h, end_h, w_start_h, w_end_h):
                    has_conflict = True
                    war_conflicts.append(
                        WarConflict(
                            war_id=w_id,
                            war_start=w_dt,
                            affected_target=f"{item['target_name']} Lv{item['current_level']}→{item['target_level']}",
                            conflict_reason=(
                                f"Hero down from +{start_h:.0f}h to +{end_h:.0f}h overlaps war window "
                                f"(+{w_start_h:.0f}h to +{w_end_h:.0f}h)."
                            ),
                            severity="blocking" if w_prio == "critical" else "warning",
                        )
                    )

        task = UpgradeTaskItem(
            task_id=f"upg_{uuid4().hex[:8]}",
            target_name=item["target_name"],
            category=item["category"],
            current_level=item["current_level"],
            target_level=item["target_level"],
            resource_type=res_type,
            cost=cost,
            duration_hours=duration,
            priority_score=round(100.0 - idx * 5.0, 1),
            builder_slot=slot,
            start_hour=round(start_h, 1),
            end_hour=round(end_h, 1),
            war_conflict=has_conflict,
            notes="Deferred past war window" if (avoid_war_conflicts and is_war_sensitive and start_h > 0) else None,
        )
        scheduled_tasks.append(task)

        label = f"{task.target_name} ({task.start_hour:.0f}h–{task.end_hour:.0f}h)"
        if is_lab:
            builder_schedule["Laboratory"].append(label)
        elif slot is not None:
            builder_schedule[f"Builder {slot}"].append(label)

    recommendations: list[str] = []
    if avoid_war_conflicts:
        recommendations.append(
            f"Scheduled {len(scheduled_tasks)} affordable upgrade(s) across {available_builders} free builder(s) while avoiding war hero downtime."
        )
    else:
        recommendations.append(
            f"Aggressive hero-first schedule queued {len(scheduled_tasks)} upgrade(s); {len(war_conflicts)} war conflict(s) flagged."
        )

    if skipped_unaffordable:
        recommendations.append("Insufficient resources for: " + ", ".join(skipped_unaffordable[:3]))
    if not req.lab_available:
        recommendations.append("Laboratory currently busy; lab tasks delayed by 48h.")

    return UpgradePlan(
        player_id=player_id,
        town_hall_level=req.town_hall_level,
        tasks=scheduled_tasks,
        builder_schedule=builder_schedule,
        resource_constraints=remaining_res,
        war_conflicts=war_conflicts,
        recommendations=recommendations,
        source_mode="deterministic_sample",
    )


def generate_progression_plan(db: Session, req: ProgressionGenerateRequest) -> ProgressionPlanResponse:
    """Validate constraints, build primary & alternative schedules, persist primary tasks, and summarize."""
    player = repo.get_player(db, req.player_id)
    if player is None:
        raise ValueError(f"Player '{req.player_id}' not found.")

    catalog = load_upgrade_catalog()
    wars = repo.list_war_schedules(db, req.player_id)
    now = datetime.now(timezone.utc)

    war_windows_hours: list[tuple[str, datetime, float, float, str]] = []
    war_items: list[WarScheduleItem] = []
    for w in wars:
        ws = _ensure_utc(w.war_start)
        we = _ensure_utc(w.war_end)
        start_h = max(0.0, (ws - now).total_seconds() / 3600.0)
        end_h = max(start_h + 1.0, (we - now).total_seconds() / 3600.0)
        war_windows_hours.append((w.id, ws, start_h, end_h, w.priority))
        war_items.append(
            WarScheduleItem(
                war_id=w.id,
                war_label=w.war_label,
                war_start=ws,
                war_end=we,
                priority=w.priority,
            )
        )

    primary_plan = _schedule_tasks(
        player_id=req.player_id,
        req=req,
        catalog=catalog,
        war_windows_hours=war_windows_hours,
        avoid_war_conflicts=req.avoid_war_hero_conflicts,
    )
    alternative_plan = _schedule_tasks(
        player_id=req.player_id,
        req=req,
        catalog=catalog,
        war_windows_hours=war_windows_hours,
        avoid_war_conflicts=not req.avoid_war_hero_conflicts,
    )

    # Persist primary schedule tasks in SQLite
    repo.replace_upgrade_tasks(db, req.player_id, primary_plan.tasks)

    llm_brief = call_structured_llm(
        "Summarize deterministic Clash of Clans upgrade schedule trade-offs in 2 sentences. Do NOT change costs or durations. Return JSON: {briefing_summary: str}.",
        primary_plan.model_dump_json(),
        max_tokens=250,
    )
    if llm_brief and isinstance(llm_brief.get("briefing_summary"), str):
        primary_plan.source_mode = "deterministic_with_llm_briefing"
        briefing_summary = llm_brief["briefing_summary"]
    else:
        briefing_summary = (
            f"Primary plan schedules {len(primary_plan.tasks)} upgrades with {len(primary_plan.war_conflicts)} war conflict(s). "
            f"Alternative plan has {len(alternative_plan.war_conflicts)} war conflict(s). "
            f"Remaining reserves after allocation: {primary_plan.resource_constraints['gold']:,} Gold, "
            f"{primary_plan.resource_constraints['elixir']:,} Elixir, "
            f"{primary_plan.resource_constraints['dark_elixir']:,} Dark Elixir."
        )

    return ProgressionPlanResponse(
        primary_plan=primary_plan,
        alternative_plan=alternative_plan,
        war_windows=war_items,
        briefing_summary=briefing_summary,
    )
