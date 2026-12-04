"""Battle Intelligence view: enemy base upload/sample analysis and manual correction."""

import httpx
import streamlit as st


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
