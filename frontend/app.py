"""WARROOM AI — Streamlit Control Dashboard (Phase 1 Foundation)."""

import os
import httpx
import streamlit as st
from dotenv import load_dotenv

from frontend.components.battle_view import render_battle_intelligence
from frontend.components.player_view import render_player_intelligence
from frontend.components.progression_view import render_village_progression
from frontend.components.sidebar import render_sidebar
from frontend.components.warroom_view import render_war_room_overview

load_dotenv()
BACKEND_URL = os.getenv("BACKEND_URL", "http://127.0.0.1:8000").rstrip("/")

st.set_page_config(
    page_title="WARROOM AI — Tactical Command Centre",
    page_icon="🛡️",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Dark tactical command-centre theme overrides
st.markdown(
    """
    <style>
    .stApp {
        background-color: #0b0f17;
        color: #e2e8f0;
    }
    section[data-testid="stSidebar"] {
        background-color: #111827;
        border-right: 1px solid #1e293b;
    }
    .war-card {
        background-color: #131a26;
        border: 1px solid #1e293b;
        border-radius: 10px;
        padding: 1rem 1.25rem;
        margin-bottom: 0.75rem;
    }
    .war-accent {
        color: #22d3ee;
        font-weight: 600;
        letter-spacing: 0.04em;
        text-transform: uppercase;
        font-size: 0.78rem;
    }
    .war-ok {
        color: #10b981;
        font-weight: 600;
    }
    </style>
    """,
    unsafe_allow_html=True,
)


def fetch_backend_json(path: str, client: httpx.Client | None = None) -> tuple[dict | None, str | None]:
    """Query the FastAPI backend with short timeout and explicit error reporting."""
    url = f"{BACKEND_URL}{path}"
    try:
        if client is not None:
            resp = client.get(url)
            resp.raise_for_status()
            return resp.json(), None
        with httpx.Client(timeout=3.0) as local_client:
            resp = local_client.get(url)
            resp.raise_for_status()
            return resp.json(), None
    except httpx.ConnectError:
        return None, f"Cannot reach backend at {BACKEND_URL}"
    except httpx.HTTPError as exc:
        return None, f"HTTP error from {path}: {exc}"


def post_backend_json(path: str, payload: dict) -> tuple[dict | None, str | None]:
    """POST JSON to FastAPI backend with timeout and error reporting."""
    url = f"{BACKEND_URL}{path}"
    try:
        with httpx.Client(timeout=5.0) as client:
            resp = client.post(url, json=payload)
            resp.raise_for_status()
            return resp.json(), None
    except httpx.ConnectError:
        return None, f"Cannot reach backend at {BACKEND_URL}"
    except httpx.HTTPError as exc:
        return None, f"HTTP error from {path}: {exc}"


DEFAULT_PLAYER_ID = "demo_player_01"

with httpx.Client(timeout=3.0) as _http_client:
    health_data, health_err = fetch_backend_json("/health", _http_client)
    status_data, status_err = fetch_backend_json("/api/status", _http_client)
    profile_data, profile_err = fetch_backend_json(f"/api/player/{DEFAULT_PLAYER_ID}/profile", _http_client)
    history_data, history_err = fetch_backend_json(f"/api/player/{DEFAULT_PLAYER_ID}/history", _http_client)

active_page = render_sidebar(health_data, health_err)

st.markdown('<div class="war-accent">WARROOM AI · COMMAND INTERFACE</div>', unsafe_allow_html=True)
st.title(active_page)

if active_page == "War Room Overview":
    render_war_room_overview(
        BACKEND_URL,
        DEFAULT_PLAYER_ID,
        health_data,
        status_data,
        profile_data,
        history_data,
    )

elif active_page == "Battle Intelligence":
    render_battle_intelligence(BACKEND_URL, status_data)

elif active_page == "Player Intelligence":
    render_player_intelligence(BACKEND_URL, DEFAULT_PLAYER_ID)

elif active_page == "Village Progression":
    render_village_progression(BACKEND_URL, DEFAULT_PLAYER_ID)

else:
    st.info(
        f"**{active_page}** module shell is registered. "
        "Core features for this page will be activated in the upcoming build phases."
    )
    if status_data:
        with st.expander("Live Backend Status Payload"):
            st.json(status_data)
