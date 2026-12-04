"""Phase 4 tests: LangGraph 4-agent War Council debate, bounded revision, events, and human controls."""

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.agents.strategist import compute_housing_space
from backend.database.connection import Base, get_db
from backend.database.seed import seed_demo_data
from backend.main import app


def _make_test_session(tmp_path):
    db_path = tmp_path / "test_phase4.db"
    engine = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    return sessionmaker(autocommit=False, autoflush=False, bind=engine)


def test_war_council_debate_revision_and_capacity(tmp_path) -> None:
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
            # 1. Analyse sample island base
            base_resp = client.post(
                "/api/battle/analyse",
                data={"town_hall_level": "13", "sample_base_name": "th13_island_base"},
            )
            assert base_resp.status_code == 201
            base_id = base_resp.json()["base_id"]

            # 2. Force Electro Dragon Spam -> Critic should object & Strategist should revise
            plan_resp = client.post(
                "/api/battle/generate-plan",
                json={
                    "base_id": base_id,
                    "player_id": "demo_player_01",
                    "preferred_strategy": "Electro Dragon Spam",
                    "army_capacity": 240,
                },
            )
            assert plan_resp.status_code == 201
            session_body = plan_resp.json()
            session_id = session_body["session_id"]
            plan = session_body["plan"]

            assert plan["initial_proposal"]["strategy_name"] == "Electro Dragon Spam"
            assert len(plan["critic_objections"]) >= 1
            assert any(o["category"] == "electro_spread_layout" for o in plan["critic_objections"])
            assert plan["revised_proposal"] is not None
            assert plan["final_recommendation"]["strategy_name"] == "Queen Charge Hybrid"
            assert compute_housing_space(plan["final_recommendation"]["army_composition"]) <= 240

            # 3. Verify persisted AgentEvents across all 4 roles
            evt_resp = client.get(f"/api/agents/{session_id}/events")
            assert evt_resp.status_code == 200
            events = evt_resp.json()
            agents_seen = {e["agent"] for e in events}
            assert {"Scout", "Strategist", "Critic", "Chief Reviewer"}.issubset(agents_seen)

            # 4. Human control endpoints (pause, resume, revise, approve, reject)
            assert client.post(f"/api/agents/{session_id}/pause").json()["status"] == "paused"
            assert client.post(f"/api/agents/{session_id}/resume").json()["status"] == "resumed"

            rev_resp = client.post(
                f"/api/battle/{session_id}/revise",
                json={"notes": "Keep 1 Freeze for TH explosion."},
            )
            assert rev_resp.status_code == 200
            assert rev_resp.json()["plan"]["approval_status"] == "revision_requested"

            app_resp = client.post(f"/api/battle/{session_id}/approve")
            assert app_resp.status_code == 200
            assert app_resp.json()["plan"]["approval_status"] == "approved"

            rej_resp = client.post(f"/api/battle/{session_id}/reject")
            assert rej_resp.status_code == 200
            assert rej_resp.json()["plan"]["approval_status"] == "rejected"

            # 5. Unknown session -> 404
            assert client.get("/api/battle/missing_sess").status_code == 404
            assert client.get("/api/agents/missing_sess/events").status_code == 404
    finally:
        app.dependency_overrides.clear()
