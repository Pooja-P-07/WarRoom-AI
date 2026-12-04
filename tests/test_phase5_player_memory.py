"""Phase 5 tests: behaviour analytics, strategic memory retrieval, and Strategist feedback loop."""

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.database.connection import Base, get_db
from backend.database.seed import seed_demo_data
from backend.main import app


def _make_test_session(tmp_path):
    db_path = tmp_path / "test_phase5.db"
    engine = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    return sessionmaker(autocommit=False, autoflush=False, bind=engine)


def test_player_insights_memory_extraction_and_strategist_feedback(tmp_path) -> None:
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
            # 1. Baseline insights from 6 seeded attacks
            ins_resp = client.get("/api/player/demo_player_01/insights")
            assert ins_resp.status_code == 200
            ins = ins_resp.json()
            assert ins["profile"]["attack_count"] == 6
            assert "Queen Charge Hybrid" in ins["recommended_strategies"]
            assert len(ins["profile"]["strengths"]) >= 1
            assert "single_inferno" in ins["category_performance"]

            # 2. Record a new attack with a distinctive lesson on ring_base
            unique_note = "Hold 1 Freeze for SE Scattershot on ring_base push."
            rec_resp = client.post(
                "/api/player/demo_player_01/record-attack",
                json={
                    "enemy_th_level": 13,
                    "strategy_used": "Queen Charge Hybrid",
                    "destruction_pct": 97.0,
                    "stars": 3,
                    "base_tags": ["ring_base", "single_inferno"],
                    "outcome_notes": unique_note,
                },
            )
            assert rec_resp.status_code == 201

            # 3. Insights updated with 7 attacks and new memory record
            ins2 = client.get("/api/player/demo_player_01/insights").json()
            assert ins2["profile"]["attack_count"] == 7
            assert any(unique_note in m["lesson_summary"] for m in ins2["memory_records"])

            # 4. Analyse ring base and run War Council -> Strategist consumes retrieved memory
            base_resp = client.post(
                "/api/battle/analyse",
                data={"town_hall_level": "13", "sample_base_name": "th13_ring_base"},
            )
            assert base_resp.status_code == 201
            base_id = base_resp.json()["base_id"]

            plan_resp = client.post(
                "/api/battle/generate-plan",
                json={
                    "base_id": base_id,
                    "player_id": "demo_player_01",
                    "preferred_strategy": "Queen Charge Hybrid",
                    "army_capacity": 300,
                },
            )
            assert plan_resp.status_code == 201
            reasoning = plan_resp.json()["plan"]["initial_proposal"]["reasoning_summary"]
            assert "strategic memory" in reasoning.lower()
    finally:
        app.dependency_overrides.clear()
