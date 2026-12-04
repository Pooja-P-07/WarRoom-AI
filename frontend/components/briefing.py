"""Plain-English Command Briefings and pop-up Battle Companion modal."""

import streamlit as st


@st.dialog("WARROOM Battle Companion — Manual Execution Guide")
def open_battle_companion_dialog(plan: dict, base: dict) -> None:
    """Pop-up step-by-step Battle Companion checklist (never automates gameplay)."""
    rec = plan["final_recommendation"]
    st.caption("Tactical companion only · Execute each step manually in Clash of Clans.")
    st.markdown(f"### {rec['strategy_name']} · Entry: `{rec['entry_point']}`")

    col_a, col_b = st.columns(2)
    with col_a:
        st.markdown("**Army Checklist**")
        for unit, count in rec.get("army_composition", {}).items():
            st.markdown(f"- {count}× {unit}")
    with col_b:
        st.markdown("**Spell Loadout**")
        for spell, count in rec.get("spells", {}).items():
            st.markdown(f"- {count}× {spell}")

    st.divider()
    st.markdown("**Phase-by-Phase Execution Checklist**")
    st.checkbox("0. Scout Check: Confirm Clan Castle lure & suspected trap zones", key=f"cmp_scout_{plan['plan_id']}")
    for idx, f_step in enumerate(rec.get("funnel_plan", [])):
        st.checkbox(f"Funnel {idx + 1}: {f_step}", key=f"cmp_fun_{plan['plan_id']}_{idx}")
    for idx, step in enumerate(rec.get("execution_steps", [])):
        st.checkbox(step, key=f"cmp_step_{plan['plan_id']}_{idx}")
    for idx, sp in enumerate(rec.get("spell_plan", [])):
        st.checkbox(f"Spell Cue {idx + 1}: {sp}", key=f"cmp_spell_{plan['plan_id']}_{idx}")

    unresolved = [u["description"] for u in base.get("uncertainties", []) if not u.get("resolved")]
    if unresolved:
        st.warning("Unverified Base Warnings:\n- " + "\n- ".join(unresolved))


def render_command_briefing(plan: dict, base: dict) -> None:
    """Render Feature 8: Plain-English Battle Briefing from validated structured data."""
    rec = plan["final_recommendation"]
    unresolved = [u["description"] for u in base.get("uncertainties", []) if not u.get("resolved")]

    st.markdown(
        f"""
        <div class="war-card">
            <div class="war-accent">Plain-English Battle Briefing · {plan['approval_status'].upper()}</div>
            <h3 style="margin:0.35rem 0;">{rec['strategy_name']} — Entry at {rec['entry_point']}</h3>
            <p style="color:#cbd5e1; margin-bottom:0.4rem;"><strong>Why it fits:</strong> {plan.get('decision_explanation') or rec['reasoning_summary']}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    b1, b2 = st.columns(2)
    with b1:
        st.markdown("**Funnel Sequence**")
        for step in rec.get("funnel_plan", []):
            st.markdown(f"- {step}")
        st.markdown("**Spell Plan**")
        for sp in rec.get("spell_plan", []):
            st.markdown(f"- {sp}")
    with b2:
        st.markdown("**Execution Steps**")
        for step in rec.get("execution_steps", []):
            st.markdown(f"- {step}")
        if plan.get("unresolved_risks") or unresolved:
            st.markdown("**Major Risks & Uncertainties**")
            for r in plan.get("unresolved_risks", [])[:3]:
                st.markdown(f"- ⚠️ {r}")

    if st.button("Open Pop-up Battle Companion", key=f"open_companion_{plan['plan_id']}"):
        open_battle_companion_dialog(plan, base)
