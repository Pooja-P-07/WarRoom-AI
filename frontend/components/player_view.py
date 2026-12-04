"""Player Intelligence & Strategic Memory dashboard view."""

import httpx
import streamlit as st


BASE_TAG_OPTIONS = [
    "ring_base",
    "island_th",
    "spread_layout",
    "compact_core",
    "single_inferno",
    "multi_inferno",
    "exposed_eagle",
    "scattershot_core",
]


def render_player_intelligence(backend_url: str, player_id: str) -> None:
    """Render Features 4 & 5: Player Behaviour Intelligence and Strategic Memory."""
    st.markdown(
        '<div class="war-accent">Features 4 & 5 · Behaviour Analytics & Strategic Memory</div>',
        unsafe_allow_html=True,
    )

    try:
        with httpx.Client(timeout=5.0) as client:
            resp = client.get(f"{backend_url}/api/player/{player_id}/insights")
            if resp.status_code != 200:
                st.error(f"Could not load player insights: {resp.text}")
                return
            insights = resp.json()
    except httpx.HTTPError as exc:
        st.error(f"Backend connection error: {exc}")
        return

    profile = insights["profile"]
    perf = profile["performance_metrics"]

    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("Total Attacks", perf.get("total_attacks", 0))
    c2.metric("Avg Destruction", f"{perf.get('avg_destruction_pct', 0)}%")
    c3.metric("3-Star Rate", f"{round(perf.get('three_star_rate', 0.0) * 100, 1)}%")
    c4.metric("Confidence", profile.get("confidence", "low").upper())
    c5.metric("Recent Trend", insights.get("recent_trend", "n/a").split("(")[0].strip().upper())

    if insights.get("data_quality_note"):
        st.caption(f"Data Quality: {insights['data_quality_note']} · Trend detail: `{insights.get('recent_trend')}`")

    st.divider()

    col_left, col_right = st.columns([3, 2])
    with col_left:
        st.subheader("Observed Strategy Performance")
        strat_stats = perf.get("strategy_stats", {})
        if strat_stats:
            strat_rows = [
                {
                    "Strategy": k,
                    "Attacks": int(v.get("count", 0)),
                    "Avg Destruction %": v.get("avg_destruction_pct", 0.0),
                    "3-Star Rate %": round(v.get("three_star_rate", 0.0) * 100, 1),
                }
                for k, v in strat_stats.items()
            ]
            st.dataframe(strat_rows, width="stretch", hide_index=True)

        cat_perf = insights.get("category_performance", {})
        if cat_perf:
            st.subheader("Performance by Enemy Base Trait (≥ 2 samples)")
            cat_rows = [
                {
                    "Base Trait": tag,
                    "Attacks": int(vals.get("count", 0)),
                    "Avg Destruction %": vals.get("avg_destruction_pct", 0.0),
                    "Avg Stars": vals.get("avg_stars", 0.0),
                }
                for tag, vals in cat_perf.items()
            ]
            st.dataframe(cat_rows, width="stretch", hide_index=True)

    with col_right:
        st.subheader("Evidence-Backed Insights")
        st.markdown("**Observed Strengths**")
        for s in profile.get("strengths", []):
            st.success(s)
        st.markdown("**Observed Weaknesses**")
        for w in profile.get("weaknesses", []):
            st.warning(w)
        st.markdown("**Recommended Strategies**")
        st.code(", ".join(insights.get("recommended_strategies", [])) or "Insufficient data", language="text")

    st.divider()
    st.subheader("Strategic Memory & Failure Prevention")
    memories = insights.get("memory_records", [])
    if memories:
        for m in memories[:8]:
            outcome = m["outcome_type"]
            badge_color = "#10b981" if outcome == "success" else ("#f87171" if outcome == "failure" else "#facc15")
            warn_html = f"<br/><span style='color:#fca5a5; font-size:0.82rem;'>Warning: {m['warning_flag']}</span>" if m.get("warning_flag") else ""
            st.markdown(
                f"""
                <div class="war-card" style="padding:0.65rem 1rem;">
                    <strong>{m['strategy_name']}</strong>
                    <span style="color:{badge_color}; float:right; font-size:0.8rem;">{outcome.upper()}</span><br/>
                    <span style="color:#cbd5e1; font-size:0.9rem;">{m['lesson_summary']}</span>
                    {warn_html}
                </div>
                """,
                unsafe_allow_html=True,
            )
    else:
        st.caption("No strategic memory lessons recorded yet.")

    with st.expander("Record New Attack Outcome (Updates Behaviour & Memory)"):
        with st.form("record_attack_form_v2"):
            col_a, col_b, col_c = st.columns(3)
            strategy_used = col_a.text_input("Strategy Used", value="Queen Charge Hybrid")
            enemy_th = col_b.number_input("Enemy TH Level", min_value=1, max_value=17, value=13)
            stars = col_c.selectbox("Stars", options=[0, 1, 2, 3], index=3)
            destruction_pct = st.slider("Destruction %", min_value=0.0, max_value=100.0, value=100.0, step=1.0)
            base_tags = st.multiselect("Enemy Base Characteristics", options=BASE_TAG_OPTIONS, default=["ring_base"])
            outcome_notes = st.text_input(
                "Execution Observation",
                value="Queen Charge cleared Eagle cleanly; Warden Tome covered TH Giga Inferno.",
            )
            if st.form_submit_button("Save Attack & Extract Lesson", type="primary"):
                try:
                    with httpx.Client(timeout=5.0) as client:
                        post_resp = client.post(
                            f"{backend_url}/api/player/{player_id}/record-attack",
                            json={
                                "enemy_th_level": int(enemy_th),
                                "strategy_used": strategy_used,
                                "destruction_pct": float(destruction_pct),
                                "stars": int(stars),
                                "base_tags": base_tags,
                                "outcome_notes": outcome_notes,
                            },
                        )
                        if post_resp.status_code >= 400:
                            st.error(post_resp.text)
                        else:
                            st.success("Attack persisted, memory lesson extracted, and insights updated!")
                            st.rerun()
                except httpx.HTTPError as exc:
                    st.error(f"Failed to record attack: {exc}")
