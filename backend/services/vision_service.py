"""Enemy Base Intelligence service: image validation, preprocessing, vision/sample analysis."""

import base64
import json
import logging
from pathlib import Path
from typing import Optional
from uuid import uuid4

import cv2
import httpx
import numpy as np
from PIL import Image, ImageDraw, ImageFont, UnidentifiedImageError

from backend.config import get_settings
from shared.contracts import (
    BaseAnalysis,
    DetectedStructure,
    ImageDimensions,
    ThreatZone,
    UncertainObservation,
)

logger = logging.getLogger("warroom.vision")

PROJECT_ROOT = Path(__file__).resolve().parents[2]
SAMPLE_BASES_DIR = PROJECT_ROOT / "data" / "sample_bases"
SAMPLE_FIXTURES_PATH = SAMPLE_BASES_DIR / "sample_bases.json"
UPLOADS_DIR = PROJECT_ROOT / "uploads"

ALLOWED_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp"}
MAX_FILE_BYTES = 10 * 1024 * 1024  # 10 MB
MIN_WIDTH = 320
MIN_HEIGHT = 240


def load_sample_fixtures() -> dict:
    """Load built-in deterministic sample base fixtures."""
    if not SAMPLE_FIXTURES_PATH.exists():
        return {}
    with SAMPLE_FIXTURES_PATH.open("r", encoding="utf-8") as f:
        return json.load(f).get("sample_bases", {})


def ensure_sample_base_images() -> None:
    """Generate deterministic tactical sample base PNGs if missing on disk."""
    fixtures = load_sample_fixtures()
    SAMPLE_BASES_DIR.mkdir(parents=True, exist_ok=True)

    for key, spec in fixtures.items():
        img_path = SAMPLE_BASES_DIR / spec["image_filename"]
        if img_path.exists():
            continue

        w = spec["image_dimensions"]["width"]
        h = spec["image_dimensions"]["height"]
        img = Image.new("RGB", (w, h), (28, 54, 34))
        draw = ImageDraw.Draw(img)

        # Tactical meadow border + grid lines
        draw.rectangle([40, 40, w - 40, h - 40], fill=(38, 72, 44), outline=(72, 120, 82), width=3)
        for gx in range(160, w - 80, 120):
            draw.line([(gx, 40), (gx, h - 40)], fill=(46, 84, 53), width=1)
        for gy in range(120, h - 60, 100):
            draw.line([(40, gy), (w - 40, gy)], fill=(46, 84, 53), width=1)

        # Draw schematic wall compartments based on layout type
        if key == "th13_ring_base":
            draw.rectangle([260, 150, 1020, 570], outline=(203, 213, 225), width=6)
            draw.rectangle([460, 220, 820, 500], outline=(148, 163, 184), width=5)
            draw.rectangle([575, 300, 705, 420], outline=(250, 204, 21), width=4)
        else:
            draw.rectangle([240, 140, 680, 580], outline=(203, 213, 225), width=6)
            draw.rectangle([790, 270, 970, 450], outline=(250, 204, 21), width=6)
            draw.rectangle([340, 290, 480, 430], outline=(148, 163, 184), width=4)

        font = ImageFont.load_default()
        draw.text((54, 52), f"WARROOM SAMPLE BASE · {spec['title']} (TH{spec['town_hall_level']})", fill=(226, 232, 240), font=font)

        # Draw structures at their exact fixture coordinates
        color_map = {
            "core": (245, 158, 11),
            "defense": (239, 68, 68),
            "resource": (56, 189, 248),
            "trap_suspect": (168, 85, 247),
            "unknown": (148, 163, 184),
        }
        for s in spec.get("structures", []):
            x, y = s["x"], s["y"]
            c = color_map.get(s.get("category", "defense"), (239, 68, 68))
            draw.rectangle([x - 22, y - 22, x + 22, y + 22], fill=(15, 23, 42), outline=c, width=3)
            short = s["name"].replace("Tower ", "").replace("Artillery", "Art.").replace("Scattershot", "Scatter")
            draw.text((x - 32, y + 26), short, fill=(248, 250, 252), font=font)

        # Subtle uncertain markers
        for u in spec.get("uncertainties", []):
            ux, uy = u.get("x"), u.get("y")
            if ux is not None and uy is not None:
                draw.ellipse([ux - 16, uy - 16, ux + 16, uy + 16], outline=(192, 132, 252), width=2)
                draw.text((ux - 5, uy - 6), "?", fill=(216, 180, 254), font=font)

        img.save(img_path, format="PNG")
        logger.info("Generated sample base image at %s", img_path)


def validate_and_preprocess_image(image_bytes: bytes, filename: str) -> tuple[Path, ImageDimensions, dict]:
    """Validate uploaded image bytes, preprocess with OpenCV/Pillow, and save to uploads/."""
    ext = Path(filename or "upload.png").suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise ValueError(f"Unsupported file extension '{ext}'. Allowed: {sorted(ALLOWED_EXTENSIONS)}")

    if not image_bytes:
        raise ValueError("Uploaded image file is empty.")
    if len(image_bytes) > MAX_FILE_BYTES:
        raise ValueError(f"Image exceeds max allowed size of {MAX_FILE_BYTES // (1024 * 1024)} MB.")

    try:
        from io import BytesIO
        with Image.open(BytesIO(image_bytes)) as pil_img:
            pil_img.verify()
        with Image.open(BytesIO(image_bytes)) as pil_img:
            rgb_img = pil_img.convert("RGB")
            width, height = rgb_img.size
    except (UnidentifiedImageError, OSError) as exc:
        raise ValueError(f"Invalid or corrupted image file: {exc}") from exc

    if width < MIN_WIDTH or height < MIN_HEIGHT:
        raise ValueError(f"Image resolution {width}x{height} is too small (minimum {MIN_WIDTH}x{MIN_HEIGHT}).")

    # OpenCV lightweight preprocessing summary (no fabricated detections)
    np_arr = np.frombuffer(image_bytes, dtype=np.uint8)
    cv_img = cv2.imdecode(np_arr, cv2.IMREAD_COLOR)
    if cv_img is None:
        raise ValueError("OpenCV failed to decode image bytes.")

    gray = cv2.cvtColor(cv_img, cv2.COLOR_BGR2GRAY)
    edges = cv2.Canny(gray, 80, 180)
    edge_density = round(float(np.count_nonzero(edges)) / float(edges.size), 4)
    mean_brightness = round(float(np.mean(gray)), 2)

    UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
    saved_name = f"upload_{uuid4().hex[:10]}.png"
    saved_path = UPLOADS_DIR / saved_name
    rgb_img.save(saved_path, format="PNG")

    metrics = {
        "edge_density": edge_density,
        "mean_brightness": mean_brightness,
    }
    return saved_path, ImageDimensions(width=width, height=height), metrics


def _build_fixture_analysis(
    base_id: str,
    fixture: dict,
    image_path: Path,
    town_hall_override: Optional[int] = None,
) -> BaseAnalysis:
    dims = fixture["image_dimensions"]
    return BaseAnalysis(
        base_id=base_id,
        town_hall_level=town_hall_override or fixture["town_hall_level"],
        structures=[DetectedStructure(**s) for s in fixture.get("structures", [])],
        threats=[ThreatZone(**t) for t in fixture.get("threats", [])],
        uncertainties=[UncertainObservation(**u) for u in fixture.get("uncertainties", [])],
        image_dimensions=ImageDimensions(**dims),
        base_characteristics=fixture.get("base_characteristics", []),
        opportunities=fixture.get("opportunities", []),
        source_mode="sample_fixture",
        image_path=str(image_path),
    )


def _call_vision_llm(image_path: Path, dims: ImageDimensions, town_hall_level: int) -> Optional[BaseAnalysis]:
    """Optional single-provider Vision LLM call when explicitly configured and demo_mode is disabled."""
    settings = get_settings()
    if not settings.llm_configured:
        return None

    base_url = (settings.llm_base_url or "https://api.openai.com/v1").rstrip("/")
    model = settings.llm_model or "gpt-4o-mini"
    b64 = base64.b64encode(image_path.read_bytes()).decode("utf-8")

    prompt = (
        f"You are analysing a Clash of Clans Town Hall {town_hall_level} base screenshot "
        f"({dims.width}x{dims.height} pixels). Identify ONLY clearly visible key structures "
        "(Town Hall, Eagle Artillery, Clan Castle, Scattershots, Inferno Towers, Air Defenses). "
        "Do NOT guess hidden traps—place unclear items in 'uncertainties'. Return strict JSON with keys: "
        "structures ([{structure_id,name,category,x,y,confidence,level_estimate}]), "
        "threats ([{zone_id,label,severity,center_x,center_y,radius,reason}]), "
        "uncertainties ([{observation_id,description,x,y,suggested_label,resolved}]), "
        "base_characteristics ([str]), opportunities ([str])."
    )

    try:
        with httpx.Client(timeout=25.0) as client:
            resp = client.post(
                f"{base_url}/chat/completions",
                headers={"Authorization": f"Bearer {settings.llm_api_key}"},
                json={
                    "model": model,
                    "response_format": {"type": "json_object"},
                    "messages": [
                        {
                            "role": "user",
                            "content": [
                                {"type": "text", "text": prompt},
                                {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64}"}},
                            ],
                        }
                    ],
                    "max_tokens": 1200,
                },
            )
            resp.raise_for_status()
            raw_content = resp.json()["choices"][0]["message"]["content"]
            parsed = json.loads(raw_content)

        # Clamp/validate pixel coordinates within image bounds
        structures = []
        for idx, s in enumerate(parsed.get("structures", [])[:20]):
            x = max(0, min(dims.width - 1, int(s.get("x", dims.width // 2))))
            y = max(0, min(dims.height - 1, int(s.get("y", dims.height // 2))))
            structures.append(
                DetectedStructure(
                    structure_id=str(s.get("structure_id", f"v_{idx}")),
                    name=str(s.get("name", "Unknown Structure")),
                    category=s.get("category", "defense") if s.get("category") in ("defense", "core", "resource", "trap_suspect", "unknown") else "unknown",
                    x=x,
                    y=y,
                    confidence=max(0.0, min(1.0, float(s.get("confidence", 0.6)))),
                    level_estimate=s.get("level_estimate"),
                )
            )
        threats = [
            ThreatZone(
                zone_id=str(t.get("zone_id", f"tz_{i}")),
                label=str(t.get("label", "Threat Zone")),
                severity=t.get("severity", "medium") if t.get("severity") in ("low", "medium", "high", "critical") else "medium",
                center_x=max(0, min(dims.width - 1, int(t.get("center_x", dims.width // 2)))),
                center_y=max(0, min(dims.height - 1, int(t.get("center_y", dims.height // 2)))),
                radius=max(20, min(200, int(t.get("radius", 70)))),
                reason=str(t.get("reason", "Identified by vision analysis.")),
            )
            for i, t in enumerate(parsed.get("threats", [])[:8])
        ]
        uncertainties = [
            UncertainObservation(
                observation_id=str(u.get("observation_id", f"u_{i}")),
                description=str(u.get("description", "Unverified region.")),
                x=max(0, min(dims.width - 1, int(u["x"]))) if u.get("x") is not None else None,
                y=max(0, min(dims.height - 1, int(u["y"]))) if u.get("y") is not None else None,
                suggested_label=u.get("suggested_label"),
                resolved=False,
            )
            for i, u in enumerate(parsed.get("uncertainties", [])[:8])
        ]
        return BaseAnalysis(
            base_id=f"base_{uuid4().hex[:10]}",
            town_hall_level=town_hall_level,
            structures=structures,
            threats=threats,
            uncertainties=uncertainties,
            image_dimensions=dims,
            base_characteristics=[str(c) for c in parsed.get("base_characteristics", [])],
            opportunities=[str(o) for o in parsed.get("opportunities", [])],
            source_mode="vision_llm",
            image_path=str(image_path),
        )
    except Exception as exc:
        logger.warning("Vision LLM call failed; falling back to sample/manual mode: %s", exc)
        return None


def analyse_enemy_base(
    *,
    town_hall_level: int = 13,
    sample_base_name: Optional[str] = None,
    image_bytes: Optional[bytes] = None,
    filename: Optional[str] = None,
    use_vision_llm: bool = False,
) -> BaseAnalysis:
    """Analyse an enemy base from a built-in sample fixture or uploaded screenshot."""
    ensure_sample_base_images()
    fixtures = load_sample_fixtures()
    base_id = f"base_{uuid4().hex[:10]}"

    if sample_base_name:
        if sample_base_name not in fixtures:
            raise ValueError(f"Unknown sample base '{sample_base_name}'.")
        spec = fixtures[sample_base_name]
        img_path = SAMPLE_BASES_DIR / spec["image_filename"]
        return _build_fixture_analysis(base_id, spec, img_path, town_hall_override=town_hall_level)

    if image_bytes is None:
        raise ValueError("Provide either an uploaded screenshot or a sample_base_name.")

    saved_path, dims, cv_metrics = validate_and_preprocess_image(image_bytes, filename or "upload.png")

    if use_vision_llm:
        llm_result = _call_vision_llm(saved_path, dims, town_hall_level)
        if llm_result is not None:
            llm_result.base_id = base_id
            return llm_result

    # Honest fallback when Vision LLM is unconfigured/unavailable:
    # Do NOT fabricate high-confidence building detections on an arbitrary screenshot.
    cx, cy = dims.width // 2, dims.height // 2
    return BaseAnalysis(
        base_id=base_id,
        town_hall_level=town_hall_level,
        structures=[
            DetectedStructure(
                structure_id="manual_core_hint",
                name="Town Hall (Unverified Center Estimate)",
                category="core",
                x=cx,
                y=cy,
                confidence=0.35,
                level_estimate=town_hall_level,
                user_corrected=False,
            )
        ],
        threats=[],
        uncertainties=[
            UncertainObservation(
                observation_id="u_vision_unconfigured",
                description=(
                    f"Image validated ({dims.width}x{dims.height}, edge_density={cv_metrics['edge_density']}). "
                    "Vision LLM is not configured or unavailable; please mark key defenses manually below."
                ),
                x=cx,
                y=cy,
                suggested_label="Confirm Town Hall / Eagle / Scattershot coordinates",
                resolved=False,
            )
        ],
        image_dimensions=dims,
        base_characteristics=[f"th{town_hall_level}_uploaded_screenshot", "awaiting_manual_verification"],
        opportunities=["Verify Town Hall and Eagle Artillery positions before launching War Council debate."],
        source_mode="manual",
        image_path=str(saved_path),
    )


def render_detection_preview(analysis: BaseAnalysis) -> bytes:
    """Render current detected structures and uncertain zones onto the base screenshot (PNG bytes)."""
    from io import BytesIO

    if not analysis.image_path or not Path(analysis.image_path).exists():
        raise FileNotFoundError("Base screenshot image not found on disk.")

    with Image.open(analysis.image_path) as base_img:
        canvas = base_img.convert("RGB")

    draw = ImageDraw.Draw(canvas)
    font = ImageFont.load_default()

    for t in analysis.threats:
        r = t.radius
        draw.ellipse(
            [t.center_x - r, t.center_y - r, t.center_x + r, t.center_y + r],
            outline=(239, 68, 68),
            width=2,
        )

    for s in analysis.structures:
        x, y = s.x, s.y
        color = (16, 185, 129) if s.user_corrected else (34, 211, 238)
        draw.ellipse([x - 10, y - 10, x + 10, y + 10], outline=color, width=3)
        tag = f"{s.name} ({int(s.confidence * 100)}%)"
        draw.text((x + 12, y - 8), tag, fill=color, font=font)

    for u in analysis.uncertainties:
        if not u.resolved and u.x is not None and u.y is not None:
            draw.rectangle([u.x - 14, u.y - 14, u.x + 14, u.y + 14], outline=(250, 204, 21), width=2)
            draw.text((u.x + 16, u.y - 6), f"? {u.suggested_label or 'Uncertain'}", fill=(250, 204, 21), font=font)

    buf = BytesIO()
    canvas.save(buf, format="PNG")
    return buf.getvalue()
