"""Page 1: Live War Room Overview — central tactical command interface."""

import httpx
import streamlit as st

from frontend.components.agent_panel import render_agent_panel
from frontend.components.briefing import render_command_briefing


def render_war_room_overview(
    backend_url: str,
    player_id: str,
    health_data: dict | None,
    status_data: dict | None,
    profile_data: dict | None,
    history_data: dict | None,
) -> None:
    """Render Feature 7: Live War Room Control Dashboard."""
    st.markdown(
        '<div class="war-accent">Feature 7 · Central Live War Room Control Dashboard</div>',
        unsafe_allow_html=True,
    )

    # Fetch live sessions, insights, and progression summary from backend
    sessions: list[dict] = []
    insights_data: dict | None = None
    prog_data: dict | None = None
    wars_data: list[dict] = []

    try:
        with httpx.Client(timeout=4.0) as client:
            sess_r = client.get(f"{backend_url}/api/battle/sessions")
            if sess_r.status_code == 200:
                sessions = sess_r.json()
            ins_r = client.get(f"{backend_url}/api/player/{player_id}/insights")
            if ins_r.status_code == 200:
                insights_data = ins_r.json()
            prog_r = client.get(f"{backend_url}/api/progression/{player_id}")
            if prog_r.status_code == 200:
                prog_data = prog_r.json()
            wars_r = client.get(f"{backend_url}/api/progression/{player_id}/wars")
            if wars_r.status_code == 200:
                wars_data = wars_r.json()
    except httpx.HTTPError as exc:
        st.error(f"Error loading live War Room state: {exc}")

    # Top Command Metrics
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Backend & SQLite", "ONLINE" if (health_data and health_data.get("status") == "ok") else "OFFLINE")
    if profile_data:
        perf = profile_data.get("performance_metrics", {})
        c2.metric(
            f"{profile_data.get('player_name')} (TH{profile_data.get('town_hall_level')})",
            f"{perf.get('avg_destruction_pct', 0)}% avg",
        )
    else:
        c2.metric("Commander", "Unavailable")
    c3.metric("War Council Sessions", len(sessions))
    c4.metric("Upcoming Wars", len(wars_data))

    st.divider()

    # Active Session Controls & Live Agent Panel
    top_l, top_r = st.columns([3, 1])
    active_session: dict | None = None
    if sessions:
        session_map = {
            s["session_id"]: f"{s['session_id']} · {s['final_recommendation']['strategy_name']} ({s['approval_status']})"
            for s in sessions
        }
        preferred_id = st.session_state.get("current_session_id")
        idx = list(session_map.keys()).index(preferred_id) if preferred_id in session_map else 0
        chosen_sid = top_l.selectbox(
            "Active War Council Session",
            options=list(session_map.keys()),
            index=idx,
            format_func=lambda k: session_map[k],
        )
        st.session_state["current_session_id"] = chosen_sid
        if top_r.button("Refresh Live Feed"):
            st.rerun()

        try:
            with httpx.Client(timeout=4.0) as client:
                det_r = client.get(f"{backend_url}/api/battle/{chosen_sid}")
                if det_r.status_code == 200:
                    active_session = det_r.json()
        except httpx.HTTPError:
            active_session = None
    else:
        top_l.info("No War Council sessions exist yet. Go to **Battle Intelligence** to analyse a base and launch a debate.")
        if top_r.button("Refresh Live Feed"):
            st.rerun()

    st.subheader("War Council Agent Status & Live Activity")
    events = active_session.get("events", []) if active_session else []
    render_agent_panel(events)

    if active_session and active_session.get("plan"):
        plan = active_session["plan"]
        base = active_session["base_analysis"]

        st.divider()
        col_map, col_brief = st.columns([5, 6])

        with col_map:
            st.subheader("Tactical Map Preview")
            try:
                with httpx.Client(timeout=4.0) as client:
                    img_r = client.get(f"{backend_url}/api/battle/base/{base['base_id']}/preview")
                    if img_r.status_code == 200:
                        st.image(img_r.content, width="stretch", caption=f"Base `{base['base_id']}` · TH{base['town_hall_level']}")
            except httpx.HTTPError:
                st.caption("Preview unavailable.")

            with st.expander("Debate Summary (Initial → Critic → Final)"):
                st.markdown(f"**Initial:** {plan['initial_proposal']['strategy_name']} ({plan['initial_proposal']['entry_point']})")
                st.markdown(f"**Critic Objections:** {len(plan['critic_objections'])}")
                for obj in plan["critic_objections"]:
                    st.caption(f"- [{obj['severity'].upper()}] {obj['issue']}")
                st.markdown(f"**Final:** {plan['final_recommendation']['strategy_name']}")

        with col_brief:
            st.subheader("Command Briefing & Human Controls")
            render_command_briefing(plan, base)

            hc1, hc2, hc3, hc4 = st.columns(4)
            with hc1:
                if st.button("Approve", key="ov_approve", type="primary"):
                    with httpx.Client(timeout=4.0) as client:
                        client.post(f"{backend_url}/api/battle/{active_session['session_id']}/approve")
                    st.rerun()
            with hc2:
                if st.button("Revise", key="ov_revise"):
                    with httpx.Client(timeout=4.0) as client:
                        client.post(f"{backend_url}/api/battle/{active_session['session_id']}/revise", json={"notes": "Reviewed from War Room Overview."})
                    st.rerun()
            with hc3:
                if st.button("Reject", key="ov_reject"):
                    with httpx.Client(timeout=4.0) as client:
                        client.post(f"{backend_url}/api/battle/{active_session['session_id']}/reject")
                    st.rerun()
            with hc4:
                if st.button("Pause", key="ov_pause"):
                    with httpx.Client(timeout=4.0) as client:
                        client.post(f"{backend_url}/api/agents/{active_session['session_id']}/pause")
                    st.rerun()

    st.divider()
    bot_l, bot_r = st.columns(2)

    with bot_l:
        st.subheader("Alerts & Strategic Memory")
        if wars_data:
            w0 = wars_data[0]
            st.warning(f"Upcoming War: **{w0['war_label']}** ({w0['war_start'][:16]} UTC) · Priority: {w0['priority'].upper()}")
        if insights_data:
            for w in insights_data["profile"].get("weaknesses", [])[:2]:
                st.info(f"Player Insight: {w}")
        if prog_data:
            st.markdown(f"**Planned Upgrades ({len(prog_data.get('tasks', []))})**")
            for t in prog_data.get("tasks", [])[:4]:
                st.caption(f"- {t['target_name']} Lv{t['current_level']}→{t['target_level']} (+{t['start_hour']:.0f}h–+{t['end_hour']:.0f}h)")

    with bot_r:
        st.subheader("Recent Attack History")
        if history_data and history_data.get("attacks"):
            rows = [
                {
                    "Strategy": a["strategy_used"],
                    "TH": f"TH{a['enemy_th_level']}",
                    "Stars": a["stars"],
                    "Destruction %": a["destruction_pct"],
                }
                for a in history_data["attacks"][:5]
            ]
            st.dataframe(rows, width="stretch", hide_index=True)
        else:
            st.caption("No attack records yet.")
