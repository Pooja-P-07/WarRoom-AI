"""WARROOM AI — Streamlit Control Dashboard (Phase 1 Foundation)."""

import os
import httpx
import streamlit as st
from dotenv import load_dotenv

from frontend.components.battle_view import render_battle_intelligence
from frontend.components.sidebar import render_sidebar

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
    col1, col2, col3, col4 = st.columns(4)
    with col1:
        st.metric("Backend API", "ONLINE" if health_data else "OFFLINE")
    with col2:
        db_state = health_data.get("database", "unknown").upper() if health_data else "DISCONNECTED"
        st.metric("SQLite Database", db_state)
    with col3:
        table_count = len(status_data.get("database_tables", [])) if status_data else 0
        st.metric("Initialized Tables", f"{table_count} / 9")
    with col4:
        mode = "DEMO" if (status_data and status_data.get("demo_mode")) else "CONFIGURED"
        st.metric("Operation Mode", mode if status_data else "UNKNOWN")

    st.divider()

    left, right = st.columns([3, 2])
    with left:
        if profile_data:
            perf = profile_data.get("performance_metrics", {})
            st.markdown(
                f"""
                <div class="war-card">
                    <div class="war-accent">Active Commander · {profile_data.get('data_source', 'sample_fixture')}</div>
                    <h3 style="margin:0.35rem 0;">{profile_data.get('player_name')} ({profile_data.get('player_tag') or 'N/A'}) · TH{profile_data.get('town_hall_level')}</h3>
                    <p style="color:#94a3b8; margin-bottom:0;">
                        Attacks: <strong>{profile_data.get('attack_count', 0)}</strong> ·
                        Avg Destruction: <strong>{perf.get('avg_destruction_pct', 0)}%</strong> ·
                        3-Star Rate: <strong>{round(perf.get('three_star_rate', 0) * 100, 1)}%</strong> ·
                        Preferred: <strong>{', '.join(profile_data.get('preferred_strategies', []))}</strong>
                    </p>
                </div>
                """,
                unsafe_allow_html=True,
            )
        elif profile_err:
            st.warning(profile_err)

        if history_data and history_data.get("attacks"):
            st.subheader("Recent Attack History (Persisted)")
            rows = [
                {
                    "Strategy": a["strategy_used"],
                    "Enemy TH": f"TH{a['enemy_th_level']}",
                    "Stars": a["stars"],
                    "Destruction %": a["destruction_pct"],
                    "Notes": a.get("outcome_notes") or "",
                }
                for a in history_data["attacks"][:5]
            ]
            st.dataframe(rows, width="stretch", hide_index=True)

        if st.button("Refresh Backend Connection"):
            st.rerun()

    with right:
        st.subheader("War Council Agents (Ready for Phase 4)")
        for agent_name, role in [
            ("Scout", "Threat & opportunity extraction"),
            ("Strategist", "Army & entry proposal + revision"),
            ("Critic", "Severity-ranked tactical objections"),
            ("Chief Reviewer", "Final attack decision & risks"),
        ]:
            st.markdown(
                f"""
                <div class="war-card" style="padding:0.75rem 1rem;">
                    <strong>{agent_name}</strong>
                    <span class="war-ok" style="float:right;">STANDBY</span><br/>
                    <span style="color:#94a3b8; font-size:0.85rem;">{role}</span>
                </div>
                """,
                unsafe_allow_html=True,
            )

elif active_page == "Battle Intelligence":
    render_battle_intelligence(BACKEND_URL, status_data)

elif active_page == "Player Intelligence":
    if profile_data:
        perf = profile_data.get("performance_metrics", {})
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Total Attacks", perf.get("total_attacks", 0))
        c2.metric("Avg Destruction", f"{perf.get('avg_destruction_pct', 0)}%")
        c3.metric("Avg Stars", perf.get("avg_stars", 0))
        c4.metric("Data Confidence", profile_data.get("confidence", "low").upper())

        st.subheader("Strategy Breakdown")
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

        with st.expander("Record New Attack Outcome (Persists to SQLite)"):
            with st.form("record_attack_form"):
                col_a, col_b, col_c = st.columns(3)
                strategy_used = col_a.text_input("Strategy Used", value="Queen Charge Hybrid")
                enemy_th = col_b.number_input("Enemy TH Level", min_value=1, max_value=17, value=13)
                stars = col_c.selectbox("Stars", options=[0, 1, 2, 3], index=2)
                destruction_pct = st.slider("Destruction %", min_value=0.0, max_value=100.0, value=88.0, step=1.0)
                outcome_notes = st.text_input("Execution Notes", value="Solid funnel, minor time pressure on cleanup.")
                submitted = st.form_submit_button("Save Attack Record")
                if submitted:
                    created, err = post_backend_json(
                        f"/api/player/{DEFAULT_PLAYER_ID}/record-attack",
                        {
                            "enemy_th_level": int(enemy_th),
                            "strategy_used": strategy_used,
                            "destruction_pct": float(destruction_pct),
                            "stars": int(stars),
                            "outcome_notes": outcome_notes,
                        },
                    )
                    if created:
                        st.success(f"Saved attack {created['attack_id']}!")
                        st.rerun()
                    else:
                        st.error(err or "Failed to save attack")
    else:
        st.warning(profile_err or "Player profile unavailable.")

else:
    st.info(
        f"**{active_page}** module shell is registered. "
        "Core features for this page will be activated in the upcoming build phases."
    )
    if status_data:
        with st.expander("Live Backend Status Payload"):
            st.json(status_data)
