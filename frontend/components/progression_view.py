"""Village Progression & Upgrade Command Centre view."""

import httpx
import streamlit as st

from frontend.components.timeline import render_upgrade_timeline


def render_village_progression(backend_url: str, player_id: str) -> None:
    """Render Feature 6: War-Aware Upgrade Scheduler & Plotly Timeline."""
    st.markdown(
        '<div class="war-accent">Feature 6 · Deterministic War-Aware Upgrade Command Centre</div>',
        unsafe_allow_html=True,
    )

    col_form, col_wars = st.columns([2, 1])

    with col_form:
        with st.form("progression_form"):
            r1, r2, r3 = st.columns(3)
            gold = r1.number_input("Available Gold", min_value=0, max_value=100_000_000, value=30_000_000, step=1_000_000)
            elixir = r2.number_input("Available Elixir", min_value=0, max_value=100_000_000, value=28_000_000, step=1_000_000)
            dark_elixir = r3.number_input("Available Dark Elixir", min_value=0, max_value=2_000_000, value=500_000, step=25_000)

            b1, b2, b3, b4 = st.columns(4)
            th_level = b1.number_input("Town Hall", min_value=1, max_value=17, value=13)
            total_builders = b2.number_input("Total Builders", min_value=1, max_value=6, value=5)
            busy_builders = b3.number_input("Busy Builders", min_value=0, max_value=5, value=1)
            lab_available = b4.checkbox("Lab Available", value=True)

            p1, p2 = st.columns([2, 1])
            priorities = p1.multiselect(
                "Priority Order (first = highest)",
                options=["offense", "hero", "lab", "defense"],
                default=["offense", "hero", "lab", "defense"],
            )
            avoid_war = p2.checkbox("Avoid Hero War Conflicts", value=True)

            submitted = st.form_submit_button("GENERATE WAR-AWARE SCHEDULE", type="primary")

        if submitted or "progression_response" not in st.session_state:
            try:
                with httpx.Client(timeout=6.0) as client:
                    resp = client.post(
                        f"{backend_url}/api/progression/generate-plan",
                        json={
                            "player_id": player_id,
                            "town_hall_level": int(th_level),
                            "gold": int(gold),
                            "elixir": int(elixir),
                            "dark_elixir": int(dark_elixir),
                            "total_builders": int(total_builders),
                            "busy_builders": int(busy_builders),
                            "lab_available": bool(lab_available),
                            "priorities": priorities or ["offense", "hero", "defense"],
                            "avoid_war_hero_conflicts": bool(avoid_war),
                        },
                    )
                    if resp.status_code >= 400:
                        st.error(resp.text)
                    else:
                        st.session_state["progression_response"] = resp.json()
            except httpx.HTTPError as exc:
                st.error(f"Failed to generate upgrade plan: {exc}")
                return

    with col_wars:
        st.markdown("**Upcoming War Schedule**")
        try:
            with httpx.Client(timeout=4.0) as client:
                w_resp = client.get(f"{backend_url}/api/progression/{player_id}/wars")
                wars = w_resp.json() if w_resp.status_code == 200 else []
        except httpx.HTTPError:
            wars = []

        for w in wars:
            st.markdown(
                f"""
                <div class="war-card" style="padding:0.6rem 0.85rem;">
                    <strong>{w['war_label']}</strong>
                    <span style="color:#f87171; float:right; font-size:0.78rem;">{w['priority'].upper()}</span><br/>
                    <span style="color:#94a3b8; font-size:0.8rem;">{w['war_start'][:16]} → {w['war_end'][:16]} UTC</span>
                </div>
                """,
                unsafe_allow_html=True,
            )

        with st.expander("Add Upcoming War Window"):
            with st.form("add_war_form"):
                war_label = st.text_input("War Label", value="Weekend Clan War")
                start_h = st.number_input("Starts in (hours)", min_value=0.0, max_value=336.0, value=12.0, step=2.0)
                dur_h = st.number_input("Duration (hours)", min_value=1.0, max_value=96.0, value=24.0, step=1.0)
                if st.form_submit_button("Add War Window"):
                    with httpx.Client(timeout=5.0) as client:
                        client.post(
                            f"{backend_url}/api/progression/{player_id}/wars",
                            json={
                                "war_label": war_label,
                                "hours_from_now_start": float(start_h),
                                "duration_hours": float(dur_h),
                                "priority": "high",
                            },
                        )
                    st.session_state.pop("progression_response", None)
                    st.rerun()

    prog = st.session_state.get("progression_response")
    if not prog:
        return

    primary = prog["primary_plan"]
    alternative = prog["alternative_plan"]
    war_windows = prog.get("war_windows", [])

    st.divider()
    st.markdown(
        f"""
        <div class="war-card">
            <div class="war-accent">Progression Briefing ({primary['source_mode']})</div>
            <p style="margin-top:0.4rem; margin-bottom:0;">{prog['briefing_summary']}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    tab_primary, tab_alt = st.tabs(["Primary Schedule (Recommended)", "Alternative Schedule Comparison"])

    with tab_primary:
        render_upgrade_timeline(primary["tasks"], war_windows, "Primary Builder & Lab Upgrade Timeline")
        for rec in primary.get("recommendations", []):
            st.info(rec)
        if primary.get("war_conflicts"):
            for wc in primary["war_conflicts"]:
                st.warning(f"War Conflict — {wc['affected_target']}: {wc['conflict_reason']}")
        if primary["tasks"]:
            rows = [
                {
                    "Target": f"{t['target_name']} Lv{t['current_level']}→{t['target_level']}",
                    "Slot": "Lab" if t["category"] == "lab" else f"Builder {t['builder_slot']}",
                    "Window": f"+{t['start_hour']:.0f}h – +{t['end_hour']:.0f}h",
                    "Cost": f"{t['cost']:,} {t['resource_type'].replace('_', ' ')}",
                    "War Conflict": "YES" if t["war_conflict"] else "No",
                    "Notes": t.get("notes") or "",
                }
                for t in primary["tasks"]
            ]
            st.dataframe(rows, width="stretch", hide_index=True)

    with tab_alt:
        render_upgrade_timeline(alternative["tasks"], war_windows, "Alternative Schedule Timeline")
        for rec in alternative.get("recommendations", []):
            st.info(rec)
        if alternative.get("war_conflicts"):
            st.markdown("**Flagged War Conflicts in Alternative Schedule**")
            for wc in alternative["war_conflicts"]:
                st.warning(f"[{wc['severity'].upper()}] {wc['affected_target']}: {wc['conflict_reason']}")
