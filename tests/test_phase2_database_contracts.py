"""Phase 2 tests: repository CRUD, idempotent seeding, and player API persistence."""

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.database import repository as repo
from backend.database.connection import Base, get_db
from backend.database.seed import seed_demo_data
from backend.main import app
from shared.contracts import (
    AgentEvent,
    AttackProposal,
    BaseAnalysis,
    DetectedStructure,
    FinalAttackPlan,
    ImageDimensions,
    ThreatZone,
)


def _make_test_session(tmp_path):
    db_path = tmp_path / "test_phase2.db"
    engine = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    return sessionmaker(autocommit=False, autoflush=False, bind=engine)


def test_idempotent_seeding_and_crud(tmp_path) -> None:
    SessionTest = _make_test_session(tmp_path)
    with SessionTest() as db:
        seed_demo_data(db)
        seed_demo_data(db)  # second run must not duplicate rows

        player = repo.get_player(db, "demo_player_01")
        assert player is not None
        assert player.name == "Commander Nova"

        attacks = repo.list_attacks(db, "demo_player_01")
        assert len(attacks) == 6

        wars = repo.list_war_schedules(db, "demo_player_01")
        assert len(wars) == 2

        memories = repo.list_memory_records(db, "demo_player_01")
        assert len(memories) == 3

        # BaseAnalysis & AttackPlan persistence round-trip
        base = BaseAnalysis(
            base_id="base_test_01",
            town_hall_level=13,
            image_dimensions=ImageDimensions(width=1280, height=720),
            structures=[
                DetectedStructure(
                    structure_id="s1",
                    name="Eagle Artillery",
                    category="core",
                    x=640,
                    y=360,
                    confidence=0.92,
                )
            ],
            threats=[
                ThreatZone(
                    zone_id="t1",
                    label="Core Splash",
                    severity="high",
                    center_x=640,
                    center_y=360,
                    reason="Eagle + Scattershot overlap",
                )
            ],
        )
        repo.save_base_analysis(db, base)
        loaded_base = repo.get_base_analysis(db, "base_test_01")
        assert loaded_base is not None
        assert loaded_base.structures[0].name == "Eagle Artillery"

        proposal = AttackProposal(
            strategy_name="Queen Charge Hybrid",
            entry_point="6 o'clock",
            reasoning_summary="Secures Eagle early.",
        )
        plan = FinalAttackPlan(
            plan_id="plan_test_01",
            session_id="sess_test_01",
            base_id="base_test_01",
            initial_proposal=proposal,
            final_recommendation=proposal,
        )
        repo.save_attack_plan(db, plan, player_id="demo_player_01")
        repo.add_agent_event(
            db,
            AgentEvent(
                event_id="evt_test_01",
                session_id="sess_test_01",
                agent="Scout",
                status="completed",
                summary="Detected core threats.",
            ),
        )
        loaded_plan = repo.get_attack_plan_by_session(db, "sess_test_01")
        loaded_events = repo.list_agent_events(db, "sess_test_01")
        assert loaded_plan is not None
        assert loaded_plan.plan_id == "plan_test_01"
        assert len(loaded_events) == 1


def test_player_api_endpoints_and_record_attack(tmp_path) -> None:
    SessionTest = _make_test_session(tmp_path)
    with SessionTest() as db:
        seed_demo_data(db)

    def override_get_db():
        db = SessionTest()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as client:
            profile_resp = client.get("/api/player/demo_player_01/profile")
            assert profile_resp.status_code == 200
            profile = profile_resp.json()
            assert profile["attack_count"] == 6
            assert profile["performance_metrics"]["total_attacks"] == 6

            hist_resp = client.get("/api/player/demo_player_01/history")
            assert hist_resp.status_code == 200
            assert hist_resp.json()["total_count"] == 6

            post_resp = client.post(
                "/api/player/demo_player_01/record-attack",
                json={
                    "enemy_th_level": 13,
                    "strategy_used": "Queen Charge Hybrid",
                    "destruction_pct": 92.0,
                    "stars": 2,
                    "base_tags": ["single_inferno"],
                    "outcome_notes": "Clean pathing, time short by 4s.",
                },
            )
            assert post_resp.status_code == 201
            created = post_resp.json()
            assert created["strategy_used"] == "Queen Charge Hybrid"

            updated_profile = client.get("/api/player/demo_player_01/profile").json()
            assert updated_profile["attack_count"] == 7

            missing = client.get("/api/player/unknown_player/profile")
            assert missing.status_code == 404
    finally:
        app.dependency_overrides.clear()
