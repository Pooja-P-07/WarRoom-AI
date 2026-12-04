"""Sidebar navigation and live backend connection indicator."""

import streamlit as st


PAGES = [
    "War Room Overview",
    "Battle Intelligence",
    "Player Intelligence",
    "Village Progression",
]


def render_sidebar(health_data: dict | None, error_msg: str | None) -> str:
    """Render tactical sidebar navigation and backend status badge."""
    with st.sidebar:
        st.markdown("## WARROOM AI")
        st.caption("Tactical Command Centre · MVP")
        st.divider()

        selected_page = st.radio(
            "COMMAND MODULES",
            options=PAGES,
            index=0,
            label_visibility="visible",
        )

        st.divider()
        st.markdown("### SYSTEM LINK")
        if health_data and health_data.get("status") == "ok":
            st.success("Backend: Connected")
            st.caption(f"Database: `{health_data.get('database', 'unknown')}`")
            mode_label = "Sample / Demo Mode" if health_data.get("demo_mode") else "Live API Mode"
            st.caption(f"Mode: **{mode_label}**")
        else:
            st.error("Backend: Offline / Error")
            if error_msg:
                st.caption(error_msg)

        st.divider()
        st.caption("Companion only · Manual gameplay execution")

    return selected_page
