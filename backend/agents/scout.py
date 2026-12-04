"""Scout Agent: extracts structured threats, opportunities, and uncertainties from BaseAnalysis."""

from pydantic import BaseModel, Field

from backend.agents.llm_client import call_structured_llm
from shared.contracts import BaseAnalysis


class ScoutReport(BaseModel):
    base_id: str
    key_threats: list[str] = Field(default_factory=list)
    attack_opportunities: list[str] = Field(default_factory=list)
    unresolved_uncertainties: list[str] = Field(default_factory=list)
    recommended_entry_corridors: list[str] = Field(default_factory=list)
    summary: str


def run_scout(base: BaseAnalysis) -> ScoutReport:
    """Inspect BaseAnalysis structures, threat zones, and uncertainties."""
    threat_lines = [
        f"{t.label} [{t.severity.upper()}] at ({t.center_x}, {t.center_y}): {t.reason}"
        for t in base.threats
    ]
    if not threat_lines:
        core_structs = [s for s in base.structures if s.category in ("core", "defense")]
        threat_lines = [
            f"{s.name} at ({s.x}, {s.y}) (confidence {int(s.confidence * 100)}%)"
            for s in core_structs[:5]
        ]

    uncertainties = [
        f"{u.description} ({u.suggested_label or 'unverified'})"
        for u in base.uncertainties
        if not u.resolved
    ]

    # Identify spatial corridors relative to image dimensions
    w = base.image_dimensions.width
    h = base.image_dimensions.height
    corridors: list[str] = []
    eagle = next((s for s in base.structures if "eagle" in s.name.lower()), None)
    th = next((s for s in base.structures if "town hall" in s.name.lower()), None)

    if eagle:
        side = "9 o'clock (West)" if eagle.x < w * 0.45 else ("3 o'clock (East)" if eagle.x > w * 0.55 else "12/6 o'clock core")
        corridors.append(f"Priority Eagle Artillery approach via {side} ({eagle.x}, {eagle.y})")
    if th:
        th_side = "3 o'clock (East)" if th.x > w * 0.6 else ("9 o'clock (West)" if th.x < w * 0.4 else "Central Core")
        corridors.append(f"Town Hall located in {th_side} ({th.x}, {th.y})")
    if not corridors:
        corridors.append(f"Standard flank entry near ({int(w * 0.25)}, {int(h * 0.5)}) pending structure verification.")

    llm_data = call_structured_llm(
        "You are the Scout Agent for WARROOM AI (Clash of Clans). Summarize defensive threats and attack opportunities from validated BaseAnalysis JSON. Return JSON with keys: key_threats (list[str]), attack_opportunities (list[str]), summary (str).",
        base.model_dump_json(),
        max_tokens=500,
    )
    if llm_data and isinstance(llm_data.get("summary"), str):
        return ScoutReport(
            base_id=base.base_id,
            key_threats=llm_data.get("key_threats") or threat_lines,
            attack_opportunities=llm_data.get("attack_opportunities") or list(base.opportunities),
            unresolved_uncertainties=uncertainties,
            recommended_entry_corridors=corridors,
            summary=llm_data["summary"],
        )

    summary = (
        f"Scout identified {len(threat_lines)} threat priority areas, "
        f"{len(base.opportunities)} tactical opportunities, and {len(uncertainties)} unresolved uncertainties "
        f"for TH{base.town_hall_level} base `{base.base_id}`."
    )
    return ScoutReport(
        base_id=base.base_id,
        key_threats=threat_lines,
        attack_opportunities=list(base.opportunities) or ["Use edge funneling to keep main squad centered."],
        unresolved_uncertainties=uncertainties,
        recommended_entry_corridors=corridors,
        summary=summary,
    )
