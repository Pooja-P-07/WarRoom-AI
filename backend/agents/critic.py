"""Critic Agent: validates army constraints, spots overlooked threats, and raises structured objections."""

from backend.agents.strategist import compute_housing_space
from shared.contracts import AttackProposal, BaseAnalysis, CriticObjection


def run_critic(
    proposal: AttackProposal,
    base: BaseAnalysis,
    memory_lessons: list[str],
    army_capacity: int = 300,
) -> list[CriticObjection]:
    """Review an AttackProposal against deterministic army constraints, base threats, and memory."""
    objections: list[CriticObjection] = []
    chars = set(base.base_characteristics)

    # 1. Deterministic housing space check
    used_space = compute_housing_space(proposal.army_composition)
    if used_space > army_capacity:
        objections.append(
            CriticObjection(
                objection_id="obj_capacity",
                severity="critical",
                category="capacity_constraint",
                issue=f"Proposed army uses {used_space} housing space, exceeding player capacity of {army_capacity}.",
                evidence=f"Army breakdown: {proposal.army_composition}",
                suggested_fix=f"Trim filler troops to <= {army_capacity} capacity.",
            )
        )

    # 2. Memory-informed / layout mismatch check (e.g. E-Drags vs spread + single Inferno)
    if "electro" in proposal.strategy_name.lower() and (
        "spread_layout" in chars or "single_inferno" in chars
    ):
        objections.append(
            CriticObjection(
                objection_id="obj_edrag_mismatch",
                severity="high",
                category="electro_spread_layout",
                issue="Electro Dragons lose chain value on wide/spread layouts and get melted by Single-Target Infernos.",
                evidence=f"Base traits: {sorted(chars)}. Memory warning: {memory_lessons[0] if memory_lessons else 'Single Infernos counter slow high-HP air units.'}",
                suggested_fix="Switch to Queen Charge Hybrid or Zap Lalo.",
            )
        )

    # 3. TH12+ Giga Inferno / Island TH protection check
    if base.town_hall_level >= 12:
        has_freeze = proposal.spells.get("Freeze", 0) >= 2
        has_tome_note = any("tome" in s.lower() or "giga" in s.lower() for s in (proposal.spell_plan + proposal.execution_steps))
        if ("island_th" in chars or not has_freeze) and not has_tome_note:
            objections.append(
                CriticObjection(
                    objection_id="obj_giga_inferno",
                    severity="high",
                    category="giga_inferno_island_th",
                    issue="TH13 Giga Inferno and/or Island moat can stall the main pack without explicit Freeze + Warden Tome timing.",
                    evidence=f"Current spells={proposal.spells}, characteristics={sorted(chars)}.",
                    suggested_fix="Reserve at least 2 Freeze spells and explicitly time Grand Warden Eternal Tome over Town Hall.",
                )
            )

    # 4. Clan Castle defense check
    has_cc = any("clan castle" in s.name.lower() for s in base.structures)
    if has_cc and proposal.spells.get("Poison", 0) == 0 and "lalo" not in proposal.strategy_name.lower():
        objections.append(
            CriticObjection(
                objection_id="obj_cc_poison",
                severity="medium",
                category="clan_castle",
                issue="Clan Castle is present on the map, but no Poison spell is allocated for ground engagement.",
                evidence=f"Spells={proposal.spells}",
                suggested_fix="Include 1 Poison spell for Queen Charge / kill-squad engagement.",
            )
        )

    # 5. Unresolved uncertainties check
    unresolved = [u for u in base.uncertainties if not u.resolved]
    if unresolved:
        has_probe = any("scout" in step.lower() or "coco" in step.lower() for step in proposal.execution_steps)
        if not has_probe:
            objections.append(
                CriticObjection(
                    objection_id="obj_uncertainties",
                    severity="medium",
                    category="uncertainty_trap_probe",
                    issue=f"{len(unresolved)} unverified trap/CC observations remain on base `{base.base_id}`.",
                    evidence=unresolved[0].description,
                    suggested_fix="Add a probe/coco unit step before committing main squad.",
                )
            )

    return objections
