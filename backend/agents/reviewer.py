"""Chief Reviewer Agent: evaluates debate output and produces FinalAttackPlan."""

from uuid import uuid4

from backend.agents.strategist import compute_housing_space
from shared.contracts import AttackProposal, BaseAnalysis, CriticObjection, FinalAttackPlan


def run_chief_reviewer(
    *,
    session_id: str,
    base: BaseAnalysis,
    initial_proposal: AttackProposal,
    objections: list[CriticObjection],
    revised_proposal: AttackProposal | None,
    army_capacity: int = 300,
    source_mode: str = "sample_fixture",
) -> FinalAttackPlan:
    """Validate revised strategy against constraints and compile the FinalAttackPlan."""
    final_rec = revised_proposal or initial_proposal
    used_space = compute_housing_space(final_rec.army_composition)

    unresolved_risks = list(final_rec.risks)
    if used_space > army_capacity:
        unresolved_risks.append(f"Housing space ({used_space}) still exceeds {army_capacity}; manual troop adjustment needed.")

    for u in base.uncertainties:
        if not u.resolved:
            note = f"Unresolved uncertainty: {u.description}"
            if note not in unresolved_risks:
                unresolved_risks.append(note)

    if objections and revised_proposal:
        explanation = (
            f"Approved {final_rec.strategy_name} from {final_rec.entry_point} ({used_space}/{army_capacity} space). "
            f"Critic raised {len(objections)} objection(s) ({', '.join(o.category for o in objections)}); "
            "Strategist revised spells, funnel safeguards, and trap-probing steps accordingly."
        )
    else:
        explanation = (
            f"Approved {final_rec.strategy_name} from {final_rec.entry_point} ({used_space}/{army_capacity} space) "
            "with no blocking Critic objections."
        )

    return FinalAttackPlan(
        plan_id=f"plan_{uuid4().hex[:10]}",
        session_id=session_id,
        base_id=base.base_id,
        initial_proposal=initial_proposal,
        critic_objections=objections,
        revised_proposal=revised_proposal,
        final_recommendation=final_rec,
        unresolved_risks=unresolved_risks,
        decision_explanation=explanation,
        approval_status="pending",
        source_mode="llm_generated" if source_mode == "llm_generated" else "sample_fixture",
    )
