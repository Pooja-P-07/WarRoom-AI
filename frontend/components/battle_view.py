"""Battle Intelligence view: enemy base upload/sample analysis and manual correction."""

import httpx
import streamlit as st

from frontend.components.agent_panel import render_agent_panel
from frontend.components.attack_map import render_attack_map
from frontend.components.briefing import open_battle_companion_dialog


def render_battle_intelligence(backend_url: str, status_data: dict | None) -> None:
    """Render Feature 1: Enemy Base Intelligence UI."""
    st.markdown(
        '<div class="war-accent">Feature 1 · Enemy Base Intelligence</div>',
        unsafe_allow_html=True,
    )

    # Fetch sample base catalog and saved bases
    sample_bases: list[dict] = []
    saved_bases: list[dict] = []
    try:
        with httpx.Client(timeout=4.0) as client:
            sb_resp = client.get(f"{backend_url}/api/battle/sample-bases")
            if sb_resp.status_code == 200:
                sample_bases = sb_resp.json().get("sample_bases", [])
            bases_resp = client.get(f"{backend_url}/api/battle/bases")
            if bases_resp.status_code == 200:
                saved_bases = bases_resp.json()
    except httpx.HTTPError as exc:
        st.error(f"Unable to load base catalog from backend: {exc}")
        return

    col_input, col_saved = st.columns([2, 1])

    with col_input:
        source_choice = st.radio(
            "Input Source",
            options=["Built-in Sample Base (Demo)", "Upload Enemy Screenshot"],
            horizontal=True,
        )
        col_th, col_opt = st.columns(2)
        enemy_th = col_th.number_input("Enemy Town Hall Level", min_value=1, max_value=17, value=13)
        llm_ready = bool(status_data and status_data.get("llm_configured"))
        use_vision = col_opt.checkbox(
            "Use Vision LLM (requires API key)",
            value=False,
            disabled=not llm_ready,
            help="Configure LLM_PROVIDER and LLM_API_KEY in .env to enable live Vision LLM detection.",
        )

        selected_sample = None
        uploaded_file = None
        if source_choice == "Built-in Sample Base (Demo)":
            if sample_bases:
                options = {b["key"]: f"{b['title']} (TH{b['town_hall_level']})" for b in sample_bases}
                selected_sample = st.selectbox(
                    "Select Sample Enemy Base",
                    options=list(options.keys()),
                    format_func=lambda k: options[k],
                )
        else:
            uploaded_file = st.file_uploader(
                "Upload Enemy Base Screenshot (PNG, JPG, WEBP)",
                type=["png", "jpg", "jpeg", "webp"],
            )

        if st.button("ANALYSE BASE", type="primary"):
            with st.spinner("Validating & analysing enemy base..."):
                try:
                    with httpx.Client(timeout=30.0) as client:
                        data = {
                            "town_hall_level": str(int(enemy_th)),
                            "use_vision_llm": "true" if use_vision else "false",
                        }
                        files = None
                        if source_choice == "Built-in Sample Base (Demo)" and selected_sample:
                            data["sample_base_name"] = selected_sample
                        elif uploaded_file is not None:
                            files = {
                                "screenshot": (
                                    uploaded_file.name,
                                    uploaded_file.getvalue(),
                                    uploaded_file.type or "image/png",
                                )
                            }
                        else:
                            st.warning("Please upload a screenshot or select a sample base first.")
                            st.stop()

                        resp = client.post(f"{backend_url}/api/battle/analyse", data=data, files=files)
                        if resp.status_code >= 400:
                            detail = resp.json().get("detail", resp.text)
                            st.error(f"Analysis failed: {detail}")
                        else:
                            created = resp.json()
                            st.session_state["current_base_id"] = created["base_id"]
                            st.success(f"Base analysed and saved (`{created['base_id']}`).")
                            st.rerun()
                except httpx.HTTPError as exc:
                    st.error(f"Request error during analysis: {exc}")

    with col_saved:
        st.markdown("**Saved Analyses (SQLite)**")
        if saved_bases:
            base_map = {
                b["base_id"]: f"{b['base_id']} · TH{b['town_hall_level']} ({b['source_mode']})"
                for b in saved_bases
            }
            current_id = st.session_state.get("current_base_id")
            idx = list(base_map.keys()).index(current_id) if current_id in base_map else 0
            picked = st.selectbox(
                "Load Persisted Base",
                options=list(base_map.keys()),
                index=idx,
                format_func=lambda k: base_map[k],
            )
            st.session_state["current_base_id"] = picked
        else:
            st.caption("No analysed bases saved yet. Run ANALYSE BASE to create one.")

    active_base_id = st.session_state.get("current_base_id")
    if not active_base_id:
        return

    # Fetch active BaseAnalysis + preview image
    try:
        with httpx.Client(timeout=5.0) as client:
            base_resp = client.get(f"{backend_url}/api/battle/base/{active_base_id}")
            if base_resp.status_code != 200:
                st.warning("Could not load selected BaseAnalysis.")
                return
            analysis = base_resp.json()
            show_raw = st.toggle("Show Raw Screenshot (hide detection overlay)", value=False)
            preview_resp = client.get(
                f"{backend_url}/api/battle/base/{active_base_id}/preview",
                params={"raw": "true" if show_raw else "false"},
            )
    except httpx.HTTPError as exc:
        st.error(f"Failed to load base preview: {exc}")
        return

    st.divider()
    st.subheader(f"Base Intelligence · `{analysis['base_id']}` (TH{analysis['town_hall_level']})")
    st.caption(
        f"Source Mode: **{analysis['source_mode'].upper()}** · "
        f"Resolution: **{analysis['image_dimensions']['width']}×{analysis['image_dimensions']['height']}** · "
        f"Detected Structures: **{len(analysis['structures'])}**"
    )

    col_img, col_intel = st.columns([3, 2])
    with col_img:
        if preview_resp.status_code == 200:
            st.image(preview_resp.content, width="stretch", caption="Cyan = Detected | Green = User Corrected | Red = Threat Zone | Yellow = Uncertain")
        else:
            st.warning("Preview image unavailable.")

    with col_intel:
        st.markdown("**Identified Threats**")
        if analysis["threats"]:
            for t in analysis["threats"]:
                st.markdown(
                    f"""
                    <div class="war-card" style="padding:0.65rem 0.9rem;">
                        <strong>{t['label']}</strong>
                        <span style="color:#f87171; float:right; font-size:0.8rem;">{t['severity'].upper()}</span><br/>
                        <span style="color:#94a3b8; font-size:0.85rem;">{t['reason']}</span>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
        else:
            st.caption("No threat zones marked yet.")

        st.markdown("**Opportunities**")
        for opp in analysis.get("opportunities", []):
            st.markdown(f"- {opp}")

        st.markdown("**Base Characteristics**")
        if analysis.get("base_characteristics"):
            st.code(", ".join(analysis["base_characteristics"]), language="text")

    st.divider()
    st.subheader("Uncertain Observations & Manual Detection Corrections")
    st.caption("Edit coordinates or names below, resolve uncertain items, and save directly to SQLite.")

    # Editable structures table
    struct_rows = [
        {
            "structure_id": s["structure_id"],
            "name": s["name"],
            "category": s["category"],
            "x": int(s["x"]),
            "y": int(s["y"]),
            "confidence": float(s["confidence"]),
            "user_corrected": bool(s.get("user_corrected", False)),
        }
        for s in analysis["structures"]
    ]
    edited_structs = st.data_editor(
        struct_rows,
        num_rows="dynamic",
        width="stretch",
        column_config={
            "category": st.column_config.SelectboxColumn(
                "category",
                options=["core", "defense", "resource", "trap_suspect", "unknown"],
                required=True,
            ),
            "x": st.column_config.NumberColumn("x", min_value=0, max_value=analysis["image_dimensions"]["width"] - 1, step=5),
            "y": st.column_config.NumberColumn("y", min_value=0, max_value=analysis["image_dimensions"]["height"] - 1, step=5),
            "confidence": st.column_config.NumberColumn("confidence", min_value=0.0, max_value=1.0, step=0.05),
        },
        key=f"struct_editor_{active_base_id}",
    )

    updated_uncertainties = []
    if analysis["uncertainties"]:
        st.markdown("**Uncertain Observations**")
        for idx, u in enumerate(analysis["uncertainties"]):
            resolved = st.checkbox(
                f"{u['description']} (Suggested: {u.get('suggested_label') or 'N/A'})",
                value=bool(u.get("resolved", False)),
                key=f"unc_{active_base_id}_{idx}",
            )
            u_copy = dict(u)
            u_copy["resolved"] = resolved
            updated_uncertainties.append(u_copy)

    if st.button("Save Manual Corrections"):
        cleaned_structs = []
        for i, row in enumerate(edited_structs):
            if not row.get("name"):
                continue
            cleaned_structs.append(
                {
                    "structure_id": row.get("structure_id") or f"manual_{i}",
                    "name": row["name"],
                    "category": row.get("category") or "defense",
                    "x": int(row.get("x") or 0),
                    "y": int(row.get("y") or 0),
                    "confidence": float(row.get("confidence") if row.get("confidence") is not None else 1.0),
                    "user_corrected": True,
                }
            )
        try:
            with httpx.Client(timeout=5.0) as client:
                corr_resp = client.put(
                    f"{backend_url}/api/battle/base/{active_base_id}/correct",
                    json={"structures": cleaned_structs, "uncertainties": updated_uncertainties},
                )
                if corr_resp.status_code >= 400:
                    st.error(f"Correction failed: {corr_resp.json().get('detail', corr_resp.text)}")
                else:
                    st.success("Detections & uncertainties updated in SQLite!")
                    st.rerun()
        except httpx.HTTPError as exc:
            st.error(f"Failed to save corrections: {exc}")

    # ------------------------------------------------------------------
    # Phase 4: Multi-Agent AI War Council
    # ------------------------------------------------------------------
    st.divider()
    st.markdown('<div class="war-accent">Feature 2 · Multi-Agent AI War Council (LangGraph)</div>', unsafe_allow_html=True)
    st.subheader("War Council Strategy Debate")

    c_cap, c_strat, c_btn = st.columns([1, 2, 1])
    army_capacity = c_cap.number_input("Army Capacity", min_value=100, max_value=400, value=300, step=10)
    pref_options = ["Auto (Personalised)", "Queen Charge Hybrid", "Zap Lalo", "Electro Dragon Spam"]
    pref_pick = c_strat.selectbox("Preferred Strategy (Optional)", options=pref_options)
    preferred_strategy = None if pref_pick == "Auto (Personalised)" else pref_pick

    if c_btn.button("LAUNCH WAR COUNCIL", type="primary"):
        with st.spinner("Running Scout → Strategist → Critic → Revision → Chief Reviewer..."):
            try:
                with httpx.Client(timeout=30.0) as client:
                    gen_resp = client.post(
                        f"{backend_url}/api/battle/generate-plan",
                        json={
                            "base_id": active_base_id,
                            "player_id": "demo_player_01",
                            "preferred_strategy": preferred_strategy,
                            "army_capacity": int(army_capacity),
                        },
                    )
                    if gen_resp.status_code >= 400:
                        st.error(f"War Council failed: {gen_resp.json().get('detail', gen_resp.text)}")
                    else:
                        session_payload = gen_resp.json()
                        st.session_state["current_session_id"] = session_payload["session_id"]
                        st.success(f"War Council completed session `{session_payload['session_id']}`!")
                        st.rerun()
            except httpx.HTTPError as exc:
                st.error(f"Request error: {exc}")

    # Load active or latest session for this base
    active_session_id = st.session_state.get("current_session_id")
    session_data = None
    if active_session_id:
        try:
            with httpx.Client(timeout=5.0) as client:
                s_resp = client.get(f"{backend_url}/api/battle/{active_session_id}")
                if s_resp.status_code == 200:
                    session_data = s_resp.json()
        except httpx.HTTPError:
            session_data = None

    if not session_data or not session_data.get("plan"):
        st.caption("Click **LAUNCH WAR COUNCIL** to run the 4-agent strategy debate on this base.")
        return

    plan = session_data["plan"]
    events = session_data.get("events", [])
    final_rec = plan["final_recommendation"]

    st.caption(
        f"Session `{session_data['session_id']}` · Status: **{plan['approval_status'].upper()}** · "
        f"Mode: **{plan['source_mode'].upper()}**"
    )

    tab_blueprint, tab_debate, tab_briefing, tab_events = st.tabs(
        ["Annotated Blueprint", "Agent Debate", "Final Attack Plan", "Live Agent Events"]
    )

    with tab_blueprint:
        render_attack_map(backend_url, active_base_id, session_data["session_id"])

    with tab_debate:
        d1, d2, d3 = st.columns(3)
        with d1:
            init_p = plan["initial_proposal"]
            st.markdown("**1. Strategist Initial Proposal**")
            st.markdown(f"- **Strategy:** {init_p['strategy_name']}")
            st.markdown(f"- **Entry:** {init_p['entry_point']}")
            st.caption(init_p["reasoning_summary"])
        with d2:
            st.markdown(f"**2. Critic Objections ({len(plan['critic_objections'])})**")
            if plan["critic_objections"]:
                for obj in plan["critic_objections"]:
                    st.warning(f"[{obj['severity'].upper()}] {obj['issue']}\n\nFix: {obj['suggested_fix']}")
            else:
                st.success("No objections raised.")
        with d3:
            rev_p = plan.get("revised_proposal")
            st.markdown("**3. Revised / Chief Reviewer Decision**")
            st.markdown(f"- **Final Strategy:** {final_rec['strategy_name']}")
            st.markdown(f"- **Entry:** {final_rec['entry_point']}")
            st.info(plan.get("decision_explanation", ""))
            if rev_p:
                st.caption(rev_p["reasoning_summary"])

    with tab_briefing:
        b1, b2 = st.columns(2)
        with b1:
            st.markdown("**Recommended Army Composition**")
            st.json(final_rec["army_composition"])
            st.markdown("**Spells**")
            st.json(final_rec["spells"])
        with b2:
            st.markdown("**Execution Steps (Manual In-Game)**")
            for step in final_rec["execution_steps"]:
                st.markdown(f"- {step}")
            if plan.get("unresolved_risks"):
                st.markdown("**Unresolved Risks**")
                for r in plan["unresolved_risks"]:
                    st.markdown(f"- ⚠️ {r}")
        if st.button("Open Pop-up Battle Companion", key=f"battle_cmp_{plan['plan_id']}"):
            open_battle_companion_dialog(plan, analysis)

    with tab_events:
        render_agent_panel(events)

    st.markdown("**Human Commander Controls** *(Approves recommendation only — manual gameplay required)*")
    hc1, hc2, hc3, hc4, hc5 = st.columns(5)
    with hc1:
        if st.button("Approve Plan"):
            with httpx.Client(timeout=5.0) as client:
                client.post(f"{backend_url}/api/battle/{session_data['session_id']}/approve")
            st.rerun()
    with hc2:
        if st.button("Request Revision"):
            with httpx.Client(timeout=5.0) as client:
                client.post(f"{backend_url}/api/battle/{session_data['session_id']}/revise", json={"notes": "Reinforce funnel & spell timing."})
            st.rerun()
    with hc3:
        if st.button("Reject Plan"):
            with httpx.Client(timeout=5.0) as client:
                client.post(f"{backend_url}/api/battle/{session_data['session_id']}/reject")
            st.rerun()
    with hc4:
        if st.button("Pause Workflow"):
            with httpx.Client(timeout=5.0) as client:
                client.post(f"{backend_url}/api/agents/{session_data['session_id']}/pause")
            st.rerun()
    with hc5:
        if st.button("Resume Workflow"):
            with httpx.Client(timeout=5.0) as client:
                client.post(f"{backend_url}/api/agents/{session_data['session_id']}/resume")
            st.rerun()
