"""Phase 3 tests: screenshot upload/validation, sample base analysis, preview, and manual corrections."""

from io import BytesIO
from pathlib import Path

from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.database.connection import Base, get_db
from backend.main import app


def _make_test_session(tmp_path):
    db_path = tmp_path / "test_phase3.db"
    engine = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    return sessionmaker(autocommit=False, autoflush=False, bind=engine)


def _make_png_bytes(width: int = 800, height: int = 600) -> bytes:
    img = Image.new("RGB", (width, height), (40, 80, 50))
    buf = BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def test_sample_base_analysis_preview_and_correction(tmp_path) -> None:
    SessionTest = _make_test_session(tmp_path)

    def override_get_db():
        db = SessionTest()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as client:
            sb_resp = client.get("/api/battle/sample-bases")
            assert sb_resp.status_code == 200
            keys = [b["key"] for b in sb_resp.json()["sample_bases"]]
            assert "th13_ring_base" in keys
            assert "th13_island_base" in keys

            analyse_resp = client.post(
                "/api/battle/analyse",
                data={"town_hall_level": "13", "sample_base_name": "th13_ring_base"},
            )
            assert analyse_resp.status_code == 201
            analysis = analyse_resp.json()
            base_id = analysis["base_id"]
            assert analysis["source_mode"] == "sample_fixture"
            assert len(analysis["structures"]) >= 5
            assert len(analysis["uncertainties"]) >= 1

            # Preview PNG endpoint
            prev_resp = client.get(f"/api/battle/base/{base_id}/preview")
            assert prev_resp.status_code == 200
            assert prev_resp.headers["content-type"] == "image/png"
            assert len(prev_resp.content) > 500

            # Out-of-bounds manual correction must return 400
            bad_corr = client.put(
                f"/api/battle/base/{base_id}/correct",
                json={
                    "structures": [
                        {
                            "structure_id": "s1",
                            "name": "Eagle Artillery",
                            "category": "core",
                            "x": 9999,
                            "y": 100,
                            "confidence": 1.0,
                            "user_corrected": True,
                        }
                    ],
                    "uncertainties": [],
                },
            )
            assert bad_corr.status_code == 400

            # Valid manual correction persists to SQLite
            updated_structs = analysis["structures"]
            updated_structs[0]["x"] = 650
            updated_structs[0]["user_corrected"] = True
            updated_uncs = analysis["uncertainties"]
            updated_uncs[0]["resolved"] = True

            corr_resp = client.put(
                f"/api/battle/base/{base_id}/correct",
                json={"structures": updated_structs, "uncertainties": updated_uncs},
            )
            assert corr_resp.status_code == 200
            saved = client.get(f"/api/battle/base/{base_id}").json()
            assert saved["structures"][0]["x"] == 650
            assert saved["structures"][0]["user_corrected"] is True
            assert saved["uncertainties"][0]["resolved"] is True
    finally:
        app.dependency_overrides.clear()


def test_screenshot_upload_validation(tmp_path) -> None:
    SessionTest = _make_test_session(tmp_path)

    def override_get_db():
        db = SessionTest()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    uploaded_path = None
    try:
        with TestClient(app) as client:
            # Invalid extension -> 400
            bad_ext = client.post(
                "/api/battle/analyse",
                data={"town_hall_level": "13"},
                files={"screenshot": ("base.txt", b"not an image", "text/plain")},
            )
            assert bad_ext.status_code == 400

            # Too small resolution -> 400
            tiny = client.post(
                "/api/battle/analyse",
                data={"town_hall_level": "13"},
                files={"screenshot": ("tiny.png", _make_png_bytes(100, 100), "image/png")},
            )
            assert tiny.status_code == 400

            # Valid uploaded PNG -> 201 manual fallback (no fabricated detections)
            good = client.post(
                "/api/battle/analyse",
                data={"town_hall_level": "13"},
                files={"screenshot": ("enemy_base.png", _make_png_bytes(800, 600), "image/png")},
            )
            assert good.status_code == 201
            body = good.json()
            assert body["source_mode"] == "manual"
            assert body["image_dimensions"] == {"width": 800, "height": 600}
            assert len(body["uncertainties"]) >= 1
            uploaded_path = Path(body["image_path"]) if body.get("image_path") else None
    finally:
        app.dependency_overrides.clear()
        if uploaded_path and uploaded_path.exists():
            uploaded_path.unlink()
