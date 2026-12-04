"""Live Agent Status Panel and Activity Feed component."""

import streamlit as st


AGENT_ROLES = [
    ("Scout", "Base threats, opportunities & uncertainties"),
    ("Strategist", "Army composition, entry & revisions"),
    ("Critic", "Constraint checks & tactical objections"),
    ("Chief Reviewer", "Final attack decision & risk sign-off"),
]


def render_agent_panel(events: list[dict]) -> None:
    """Render live 4-agent status badges and persisted AgentEvent activity feed."""
    latest_by_agent: dict[str, dict] = {}
    for evt in events:
        latest_by_agent[evt["agent"]] = evt

    cols = st.columns(4)
    for idx, (agent_name, role_desc) in enumerate(AGENT_ROLES):
        evt = latest_by_agent.get(agent_name)
        status_txt = evt["status"].upper() if evt else "STANDBY"
        color = "#10b981" if status_txt in ("COMPLETED", "REVISED") else (
            "#f87171" if status_txt == "OBJECTION" else (
                "#22d3ee" if status_txt == "STARTED" else "#94a3b8"
            )
        )
        with cols[idx]:
            st.markdown(
                f"""
                <div class="war-card" style="padding:0.75rem 0.9rem;">
                    <strong>{agent_name}</strong>
                    <span style="color:{color}; float:right; font-size:0.78rem; font-weight:600;">{status_txt}</span><br/>
                    <span style="color:#94a3b8; font-size:0.8rem;">{role_desc}</span>
                </div>
                """,
                unsafe_allow_html=True,
            )

    if events:
        with st.expander("Live Backend Activity Feed", expanded=True):
            rows = [
                {
                    "Agent": e["agent"],
                    "Status": e["status"].upper(),
                    "Summary": e["summary"],
                    "Timestamp": e["timestamp"][:19].replace("T", " "),
                }
                for e in events
            ]
            st.dataframe(rows, width="stretch", hide_index=True)
    else:
        st.caption("No War Council events recorded yet. Analyse a base and launch the War Council to see live events.")
