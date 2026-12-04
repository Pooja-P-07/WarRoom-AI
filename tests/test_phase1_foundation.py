"""Phase 1 Foundation smoke tests: contracts, SQLite schema, and FastAPI endpoints."""

from fastapi.testclient import TestClient

from backend.database.connection import init_db
from backend.main import app
from shared.contracts import (
    AgentEvent,
    AttackProposal,
    BaseAnalysis,
    FinalAttackPlan,
    ImageDimensions,
    PlayerProfile,
    UpgradePlan,
)


def test_pydantic_contracts_instantiate() -> None:
    base = BaseAnalysis(
        base_id="base_001",
        town_hall_level=13,
        image_dimensions=ImageDimensions(width=1280, height=720),
    )
    profile = PlayerProfile(player_id="player_001", town_hall_level=13)
    proposal = AttackProposal(
        strategy_name="Queen Charge Hybrid",
        entry_point="3 o'clock",
        reasoning_summary="Isolates Eagle Artillery before main push.",
    )
    event = AgentEvent(
        event_id="evt_001",
        session_id="sess_001",
        agent="Scout",
        status="completed",
        summary="Identified central Eagle Artillery and two single-target Infernos.",
    )
    final_plan = FinalAttackPlan(
        plan_id="plan_001",
        session_id="sess_001",
        base_id=base.base_id,
        initial_proposal=proposal,
        final_recommendation=proposal,
    )
    upgrade_plan = UpgradePlan(player_id=profile.player_id, town_hall_level=13)

    assert base.town_hall_level == 13
    assert final_plan.approval_status == "pending"
    assert upgrade_plan.source_mode == "deterministic_sample"
    assert event.agent == "Scout"


def test_health_and_status_endpoints() -> None:
    init_db()
    with TestClient(app) as client:
        health_resp = client.get("/health")
        assert health_resp.status_code == 200
        health_body = health_resp.json()
        assert health_body["status"] == "ok"
        assert health_body["database"] == "connected"

        status_resp = client.get("/api/status")
        assert status_resp.status_code == 200
        status_body = status_resp.json()
        expected_tables = {
            "agent_events",
            "attack_plans",
            "attacks",
            "base_analyses",
            "memory_records",
            "player_metrics",
            "players",
            "upgrade_tasks",
            "war_schedules",
        }
        assert expected_tables.issubset(set(status_body["database_tables"]))
