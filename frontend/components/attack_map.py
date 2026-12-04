"""Tactical Attack Blueprint side-by-side comparison component."""

import httpx
import streamlit as st


def render_attack_map(backend_url: str, base_id: str, session_id: str) -> None:
    """Display original enemy base alongside the OpenCV/Pillow annotated attack blueprint."""
    raw_bytes: bytes | None = None
    bp_bytes: bytes | None = None

    try:
        with httpx.Client(timeout=5.0) as client:
            raw_r = client.get(f"{backend_url}/api/battle/base/{base_id}/preview", params={"raw": "true"})
            if raw_r.status_code == 200:
                raw_bytes = raw_r.content
            bp_r = client.get(f"{backend_url}/api/battle/{session_id}/blueprint")
            if bp_r.status_code == 200:
                bp_bytes = bp_r.content
    except httpx.HTTPError as exc:
        st.error(f"Failed to load tactical blueprint: {exc}")
        return

    c_orig, c_bp = st.columns(2)
    with c_orig:
        st.markdown("**Original Base Screenshot**")
        if raw_bytes:
            st.image(raw_bytes, width="stretch")
        else:
            st.caption("Original image unavailable.")

    with c_bp:
        st.markdown("**Annotated Attack Blueprint (Proposed Plan)**")
        if bp_bytes:
            st.image(bp_bytes, width="stretch")
            st.download_button(
                "Download Tactical Blueprint (PNG)",
                data=bp_bytes,
                file_name=f"warroom_blueprint_{session_id}.png",
                mime="image/png",
                key=f"dl_bp_{session_id}",
            )
        else:
            st.caption("Annotated blueprint unavailable.")
