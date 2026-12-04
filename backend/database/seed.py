"""Idempotent demo/sample seed loader for WARROOM AI."""

import json
import logging
from datetime import datetime, timedelta, timezone
from pathlib import Path

from sqlalchemy.orm import Session

from backend.database import repository as repo

logger = logging.getLogger("warroom.seed")

PROJECT_ROOT = Path(__file__).resolve().parents[2]
SAMPLE_HISTORY_PATH = PROJECT_ROOT / "data" / "sample_history.json"


def seed_demo_data(db: Session) -> None:
    """Populate SQLite with deterministic sample data if empty (idempotent)."""
    if not SAMPLE_HISTORY_PATH.exists():
        logger.warning("Sample history file missing at %s; skipping seed.", SAMPLE_HISTORY_PATH)
        return

    with SAMPLE_HISTORY_PATH.open("r", encoding="utf-8") as f:
        data = json.load(f)

    p = data["player"]
    existing_player = repo.get_player(db, p["id"])
    if existing_player is not None:
        return

    logger.info("Seeding sample demo data for player %s...", p["id"])
    repo.upsert_player(
        db,
        player_id=p["id"],
        player_tag=p.get("player_tag"),
        name=p["name"],
        town_hall_level=p["town_hall_level"],
        army_capacity=p["army_capacity"],
        troops=p.get("troops", {}),
        heroes=p.get("heroes", {}),
        spells=p.get("spells", {}),
        preferred_strategies=p.get("preferred_strategies", []),
        data_source=p.get("data_source", "sample_fixture"),
    )

    for atk in data.get("attacks", []):
        repo.create_attack(
            db,
            attack_id=atk["id"],
            player_id=p["id"],
            enemy_th_level=atk["enemy_th_level"],
            strategy_used=atk["strategy_used"],
            army_composition=atk.get("army_composition", {}),
            destruction_pct=atk["destruction_pct"],
            stars=atk["stars"],
            base_tags=atk.get("base_tags", []),
            outcome_notes=atk.get("outcome_notes"),
        )

    now = datetime.now(timezone.utc)
    for war in data.get("war_schedules", []):
        start = now + timedelta(hours=war["hours_from_now_start"])
        end = start + timedelta(hours=war["duration_hours"])
        repo.create_war_schedule(
            db,
            war_id=war["id"],
            player_id=p["id"],
            war_label=war["war_label"],
            war_start=start,
            war_end=end,
            priority=war.get("priority", "high"),
        )

    for mem in data.get("memory_records", []):
        repo.create_memory_record(
            db,
            memory_id=mem["id"],
            player_id=p["id"],
            attack_id=mem.get("attack_id"),
            strategy_name=mem["strategy_name"],
            base_tags=mem.get("base_tags", []),
            outcome_type=mem["outcome_type"],
            lesson_summary=mem["lesson_summary"],
            warning_flag=mem.get("warning_flag"),
        )

    logger.info("Sample demo seed completed.")
