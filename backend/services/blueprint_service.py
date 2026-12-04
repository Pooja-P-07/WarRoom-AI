"""Annotated Attack Blueprint generator using OpenCV and Pillow."""

import logging
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from shared.contracts import BaseAnalysis, FinalAttackPlan

logger = logging.getLogger("warroom.blueprint")

PROJECT_ROOT = Path(__file__).resolve().parents[2]
UPLOADS_DIR = PROJECT_ROOT / "uploads"


def _clamp(val: int, lo: int, hi: int) -> int:
    return max(lo, min(hi, val))


def _find_structure(base: BaseAnalysis, keyword: str):
    for s in base.structures:
        if keyword.lower() in s.name.lower():
            return s
    return None


def generate_attack_blueprint(
    base: BaseAnalysis,
    plan: FinalAttackPlan,
) -> Path:
    """Render tactical arrows, funnel zones, spell markers, threat rings, numbered steps, and legend."""
    if not base.image_path or not Path(base.image_path).exists():
        raise FileNotFoundError("Original base screenshot not found on disk.")

    cv_img = cv2.imread(str(base.image_path), cv2.IMREAD_COLOR)
    if cv_img is None:
        raise ValueError(f"OpenCV could not read image at {base.image_path}")

    h, w = cv_img.shape[:2]
    overlay = cv_img.copy()

    # 1. Threat zones (translucent red circles)
    for t in base.threats:
        cx = _clamp(t.center_x, 0, w - 1)
        cy = _clamp(t.center_y, 0, h - 1)
        r = _clamp(t.radius, 25, 160)
        cv2.circle(overlay, (cx, cy), r, (60, 60, 235), -1)
        cv2.circle(cv_img, (cx, cy), r, (68, 68, 239), 2)

    cv_img = cv2.addWeighted(overlay, 0.20, cv_img, 0.80, 0)

    # 2. Entry point, primary targets, and attack arrows
    rec = plan.final_recommendation
    ex, ey = rec.entry_coords if rec.entry_coords else (int(w * 0.2), int(h * 0.5))
    ex = _clamp(int(ex), 40, w - 40)
    ey = _clamp(int(ey), 40, h - 40)

    eagle = _find_structure(base, "eagle")
    th = _find_structure(base, "town hall")
    cc = _find_structure(base, "clan castle")
    scatter = _find_structure(base, "scattershot")

    t1 = (eagle.x, eagle.y) if eagle else (int(w * 0.45), int(h * 0.45))
    t2 = (th.x, th.y) if th else (int(w * 0.55), int(h * 0.5))

    # Funnel zones flanking the entry point
    funnel_1 = (_clamp(ex - 55, 30, w - 130), _clamp(ey - 135, 30, h - 90))
    funnel_2 = (_clamp(ex - 55, 30, w - 130), _clamp(ey + 65, 30, h - 90))
    for f_idx, (fx, fy) in enumerate((funnel_1, funnel_2), start=1):
        cv2.rectangle(cv_img, (fx, fy), (fx + 95, fy + 65), (16, 185, 129), 2)
        cv2.putText(cv_img, f"FUNNEL {f_idx}", (fx + 6, fy + 22), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (167, 243, 208), 1, cv2.LINE_AA)

    # Main directional attack arrows (BGR cyan & bright teal)
    cv2.arrowedLine(cv_img, (ex, ey), t1, (238, 211, 34), 4, tipLength=0.14)
    if t1 != t2:
        cv2.arrowedLine(cv_img, t1, t2, (129, 185, 16), 4, tipLength=0.14)

    # 3. Switch to Pillow for crisp typography, numbered badges, spells, and legend
    rgb_img = cv2.cvtColor(cv_img, cv2.COLOR_BGR2RGB)
    pil_img = Image.fromarray(rgb_img)
    draw = ImageDraw.Draw(pil_img)
    font = ImageFont.load_default()

    # Unverified / uncertain zones (clearly distinguished with yellow dashed-style outline & '?')
    for u in base.uncertainties:
        if not u.resolved and u.x is not None and u.y is not None:
            ux = _clamp(u.x, 20, w - 20)
            uy = _clamp(u.y, 20, h - 20)
            draw.rectangle([ux - 18, uy - 18, ux + 18, uy + 18], outline=(250, 204, 21), width=2)
            draw.text((ux + 20, uy - 8), f"? UNVERIFIED: {u.suggested_label or 'Trap/CC'}", fill=(254, 240, 138), font=font)

    # Spell markers mapped onto real structure coordinates
    spell_targets: list[tuple[str, str, tuple[int, int], tuple[int, int, int]]] = []
    spells = rec.spells or {}
    if spells.get("Rage", 0) > 0:
        spell_targets.append(("R", f"Rage x{spells['Rage']}", ((ex + t1[0]) // 2, (ey + t1[1]) // 2), (192, 132, 252)))
    if spells.get("Freeze", 0) > 0:
        spell_targets.append(("F", f"Freeze x{spells['Freeze']}", (t2[0] + 24, t2[1] - 24), (56, 189, 248)))
    if spells.get("Poison", 0) > 0 and cc is not None:
        spell_targets.append(("P", "Poison (CC)", (cc.x, cc.y - 24), (249, 115, 22)))
    if spells.get("Heal", 0) > 0 and scatter is not None:
        spell_targets.append(("H", f"Heal x{spells['Heal']}", (scatter.x, scatter.y), (250, 204, 21)))
    if spells.get("Lightning", 0) > 0 and scatter is not None:
        spell_targets.append(("Z", f"Zap x{spells['Lightning']}", (scatter.x, scatter.y), (96, 165, 250)))

    for code, label, (sx, sy), color in spell_targets:
        sx = _clamp(sx, 24, w - 100)
        sy = _clamp(sy, 24, h - 24)
        draw.ellipse([sx - 15, sy - 15, sx + 15, sy + 15], fill=(15, 23, 42), outline=color, width=3)
        draw.text((sx - 4, sy - 6), code, fill=color, font=font)
        draw.text((sx + 18, sy - 6), label, fill=color, font=font)

    # Numbered execution steps along path
    step_points = [
        ("1", "Entry", (ex, ey)),
        ("2", "Core/Eagle", t1),
        ("3", "TH Push", t2),
    ]
    for num, lbl, (px, py) in step_points:
        px = _clamp(px, 24, w - 80)
        py = _clamp(py, 24, h - 24)
        draw.ellipse([px - 13, py - 13, px + 13, py + 13], fill=(34, 211, 238), outline=(11, 15, 23), width=2)
        draw.text((px - 3, py - 6), num, fill=(11, 15, 23), font=font)
        draw.text((px - 22, py - 26), lbl, fill=(224, 242, 254), font=font)

    # Header banner & Legend panel
    draw.rectangle([0, 0, w, 34], fill=(11, 15, 23))
    draw.text(
        (14, 10),
        f"WARROOM AI TACTICAL BLUEPRINT · {rec.strategy_name.upper()} · ENTRY: {rec.entry_point.upper()} · PROPOSED PLAN (NOT PATH SIM)",
        fill=(34, 211, 238),
        font=font,
    )

    legend_h = 92
    draw.rectangle([14, h - legend_h - 14, 490, h - 14], fill=(15, 23, 42), outline=(51, 65, 85), width=2)
    draw.text((24, h - legend_h - 4), "LEGEND:", fill=(34, 211, 238), font=font)
    draw.text((24, h - legend_h + 14), "Cyan/Teal Arrows = Proposed Attack Path | 1-3 = Sequence", fill=(226, 232, 240), font=font)
    draw.text((24, h - legend_h + 30), "Green Boxes = Funnel Zones | R/F/P/H/Z = Spell Placements", fill=(167, 243, 208), font=font)
    draw.text((24, h - legend_h + 46), "Red Shaded Rings = Threat Zones | Yellow ? = Unverified Area", fill=(252, 165, 165), font=font)
    draw.text((24, h - legend_h + 62), f"Mode: {plan.source_mode.upper()} · Status: {plan.approval_status.upper()}", fill=(148, 163, 184), font=font)

    UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
    out_path = UPLOADS_DIR / f"blueprint_{plan.session_id}.png"
    pil_img.save(out_path, format="PNG")
    logger.info("Generated annotated attack blueprint at %s", out_path)
    return out_path
