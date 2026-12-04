"""Battle Intelligence & Base Analysis API endpoints."""

from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile, status
from sqlalchemy.orm import Session

from backend.database import repository as repo
from backend.database.connection import get_db
from backend.schemas.battle import BaseCorrectionRequest
from backend.services.vision_service import (
    analyse_enemy_base,
    ensure_sample_base_images,
    load_sample_fixtures,
    render_detection_preview,
)
from shared.contracts import BaseAnalysis

router = APIRouter(prefix="/api/battle", tags=["Battle"])


@router.get("/sample-bases")
def list_sample_bases() -> dict:
    """List built-in deterministic sample enemy bases."""
    ensure_sample_base_images()
    fixtures = load_sample_fixtures()
    return {
        "sample_bases": [
            {
                "key": key,
                "title": spec["title"],
                "town_hall_level": spec["town_hall_level"],
                "characteristics": spec.get("base_characteristics", []),
            }
            for key, spec in fixtures.items()
        ]
    }


@router.get("/bases", response_model=list[BaseAnalysis])
def list_saved_bases(limit: int = 20, db: Session = Depends(get_db)) -> list[BaseAnalysis]:
    """Return persisted BaseAnalysis records."""
    return repo.list_base_analyses(db, limit=limit)


@router.get("/base/{base_id}", response_model=BaseAnalysis)
def get_base(base_id: str, db: Session = Depends(get_db)) -> BaseAnalysis:
    """Retrieve a persisted BaseAnalysis by ID."""
    analysis = repo.get_base_analysis(db, base_id)
    if analysis is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"BaseAnalysis '{base_id}' not found")
    return analysis


@router.get("/base/{base_id}/preview")
def get_base_preview(base_id: str, raw: bool = False, db: Session = Depends(get_db)) -> Response:
    """Return raw screenshot or Pillow-annotated detection preview PNG."""
    analysis = repo.get_base_analysis(db, base_id)
    if analysis is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"BaseAnalysis '{base_id}' not found")

    try:
        if raw:
            if not analysis.image_path or not Path(analysis.image_path).exists():
                raise FileNotFoundError("Raw screenshot not found")
            png_bytes = Path(analysis.image_path).read_bytes()
        else:
            png_bytes = render_detection_preview(analysis)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

    return Response(content=png_bytes, media_type="image/png")


@router.post("/analyse", response_model=BaseAnalysis, status_code=status.HTTP_201_CREATED)
async def analyse_base_endpoint(
    town_hall_level: int = Form(13, ge=1, le=17),
    sample_base_name: Optional[str] = Form(None),
    use_vision_llm: bool = Form(False),
    screenshot: Optional[UploadFile] = File(None),
    db: Session = Depends(get_db),
) -> BaseAnalysis:
    """Upload and validate an enemy base screenshot (or pick a sample base) and persist BaseAnalysis."""
    image_bytes: Optional[bytes] = None
    filename: Optional[str] = None

    if screenshot is not None and screenshot.filename:
        image_bytes = await screenshot.read()
        filename = screenshot.filename

    try:
        analysis = analyse_enemy_base(
            town_hall_level=town_hall_level,
            sample_base_name=sample_base_name or None,
            image_bytes=image_bytes,
            filename=filename,
            use_vision_llm=use_vision_llm,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    repo.save_base_analysis(db, analysis)
    return analysis


@router.put("/base/{base_id}/correct", response_model=BaseAnalysis)
def correct_base_detections(
    base_id: str,
    payload: BaseCorrectionRequest,
    db: Session = Depends(get_db),
) -> BaseAnalysis:
    """Apply manual player corrections to detected structures and uncertain observations."""
    existing = repo.get_base_analysis(db, base_id)
    if existing is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"BaseAnalysis '{base_id}' not found")

    max_w = existing.image_dimensions.width
    max_h = existing.image_dimensions.height
    for s in payload.structures:
        if s.x >= max_w or s.y >= max_h:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Structure '{s.name}' coordinates ({s.x}, {s.y}) exceed image bounds {max_w}x{max_h}.",
            )

    existing.structures = payload.structures
    existing.uncertainties = payload.uncertainties
    repo.save_base_analysis(db, existing)
    return existing
