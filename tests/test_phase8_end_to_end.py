"""Phase 8 end-to-end integration test across all 8 WARROOM AI modules."""

from io import BytesIO
from pathlib import Path

from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.database.connection import Base, get_db
from backend.database.seed import seed_demo_data
from backend.main import app


def _make_test_session(tmp_path):
    db_path = tmp_path / "test_phase8_e2e.db"
    engine = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    return sessionmaker(autocommit=False, autoflush=False, bind=engine)


def test_full_end_to_end_demo_flow(tmp_path) -> None:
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
    generated_bp: Path | None = None
    try:
        with TestClient(app) as client:
            # 1. Health & status
            assert client.get("/health").json()["status"] == "ok"
            status_body = client.get("/api/status").json()
            assert len(status_body["database_tables"]) == 9

            # 2. Analyse sample base
            base = client.post(
                "/api/battle/analyse",
                data={"town_hall_level": "13", "sample_base_name": "th13_ring_base"},
            ).json()
            base_id = base["base_id"]

            # 3. Manual correction
            structures = base["structures"]
            structures[0]["user_corrected"] = True
            corr_resp = client.put(
                f"/api/battle/base/{base_id}/correct",
                json={"structures": structures, "uncertainties": base["uncertainties"]},
            )
            assert corr_resp.status_code == 200

            # 4. Run 4-agent LangGraph War Council -> creates plan + events + blueprint PNG
            session = client.post(
                "/api/battle/generate-plan",
                json={
                    "base_id": base_id,
                    "player_id": "demo_player_01",
                    "preferred_strategy": "Queen Charge Hybrid",
                    "army_capacity": 300,
                },
            ).json()
            session_id = session["session_id"]
            assert session["blueprint_path"] == f"/api/battle/{session_id}/blueprint"
            generated_bp = Path(__file__).resolve().parents[1] / "uploads" / f"blueprint_{session_id}.png"

            # 5. Fetch Annotated Blueprint PNG and validate dimensions match 1280x720
            bp_resp = client.get(session["blueprint_path"])
            assert bp_resp.status_code == 200
            assert bp_resp.headers["content-type"] == "image/png"
            with Image.open(BytesIO(bp_resp.content)) as bp_img:
                assert bp_img.size == (1280, 720)

            # 6. Human Approve & Live Agent Events
            assert client.post(f"/api/battle/{session_id}/approve").json()["plan"]["approval_status"] == "approved"
            events = client.get(f"/api/agents/{session_id}/events").json()
            assert len(events) >= 7

            # 7. Record post-battle outcome -> updates Player Insights & Memory
            rec = client.post(
                "/api/player/demo_player_01/record-attack",
                json={
                    "enemy_th_level": 13,
                    "strategy_used": "Queen Charge Hybrid",
                    "destruction_pct": 100.0,
                    "stars": 3,
                    "base_tags": ["ring_base"],
                    "outcome_notes": "Blueprint funneling kept Miners on core.",
                    "base_analysis_id": base_id,
                },
            )
            assert rec.status_code == 201
            insights = client.get("/api/player/demo_player_01/insights").json()
            assert insights["profile"]["attack_count"] == 7

            # 8. Generate war-aware Village Progression schedule
            prog = client.post(
                "/api/progression/generate-plan",
                json={
                    "player_id": "demo_player_01",
                    "town_hall_level": 13,
                    "gold": 25000000,
                    "elixir": 25000000,
                    "dark_elixir": 500000,
                    "total_builders": 5,
                    "busy_builders": 1,
                    "lab_available": True,
                    "priorities": ["offense", "hero", "lab", "defense"],
                    "avoid_war_hero_conflicts": True,
                },
            ).json()
            assert len(prog["primary_plan"]["tasks"]) >= 1
            assert len(prog["primary_plan"]["war_conflicts"]) == 0
    finally:
        app.dependency_overrides.clear()
        if generated_bp and generated_bp.exists():
            generated_bp.unlink()
