"""Phase 6 tests: deterministic resource constraints, war-conflict avoidance, and progression API."""

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.database.connection import Base, get_db
from backend.database.seed import seed_demo_data
from backend.main import app


def _make_test_session(tmp_path):
    db_path = tmp_path / "test_phase6.db"
    engine = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    return sessionmaker(autocommit=False, autoflush=False, bind=engine)


def test_progression_constraints_and_war_conflict_avoidance(tmp_path) -> None:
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
            # 1. Generate war-safe schedule with ample Dark Elixir and 0 Gold
            resp = client.post(
                "/api/progression/generate-plan",
                json={
                    "player_id": "demo_player_01",
                    "town_hall_level": 13,
                    "gold": 0,
                    "elixir": 28000000,
                    "dark_elixir": 500000,
                    "total_builders": 5,
                    "busy_builders": 1,
                    "lab_available": True,
                    "priorities": ["hero", "offense", "lab", "defense"],
                    "avoid_war_hero_conflicts": True,
                },
            )
            assert resp.status_code == 200
            body = resp.json()
            primary = body["primary_plan"]
            alternative = body["alternative_plan"]

            # Gold=0 must prevent gold-costing defense upgrades from being scheduled
            assert all(t["resource_type"] != "gold" for t in primary["tasks"])
            # Primary plan avoids war conflicts; alternative flags them
            assert len(primary["war_conflicts"]) == 0
            assert len(alternative["war_conflicts"]) >= 1

            # 2. Persisted tasks retrievable via GET
            get_resp = client.get("/api/progression/demo_player_01")
            assert get_resp.status_code == 200
            assert len(get_resp.json()["tasks"]) == len(primary["tasks"])

            # 3. Add custom war window and PUT update
            war_resp = client.post(
                "/api/progression/demo_player_01/wars",
                json={
                    "war_label": "League Match 1",
                    "hours_from_now_start": 2.0,
                    "duration_hours": 24.0,
                    "priority": "critical",
                },
            )
            assert war_resp.status_code == 201

            put_resp = client.put(
                "/api/progression/demo_player_01",
                json={
                    "player_id": "demo_player_01",
                    "town_hall_level": 13,
                    "gold": 25000000,
                    "elixir": 25000000,
                    "dark_elixir": 500000,
                    "total_builders": 5,
                    "busy_builders": 1,
                    "lab_available": True,
                    "priorities": ["offense", "hero", "defense"],
                    "avoid_war_hero_conflicts": True,
                },
            )
            assert put_resp.status_code == 200
            assert len(put_resp.json()["war_windows"]) == 3
    finally:
        app.dependency_overrides.clear()
