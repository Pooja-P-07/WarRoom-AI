# WARROOM AI

**An adaptive, multi-agent strategic command centre that transforms Clash of Clans gameplay data into personalised, explainable battle and progression decisions.**

> **Product Boundary Notice:** WARROOM AI is a strategic companion only. It **never** automates troop deployment, reads live gameplay screens, or controls the game client. Human approval and manual in-game execution are always required.

---

## Key Features (All 8 Modules)
1. **Enemy Base Intelligence** (`OpenCV` + `Pillow` + optional Vision LLM): Validates uploaded screenshots, extracts structures/threat zones/uncertainties, supports manual coordinate corrections, and ships with deterministic TH13 sample fixtures (`th13_ring_base`, `th13_island_base`).
2. **Multi-Agent AI War Council** (`LangGraph`): Bounded `Scout → Strategist → Critic → Strategist Revision → Chief Reviewer` workflow with deterministic capacity/threat auditing and persisted `AgentEvent` telemetry.
3. **Annotated Attack Blueprint** (`OpenCV` + `Pillow`): Overlays directional attack arrows, funnel zones, spell placements, threat rings, numbered steps, unverified warnings, and a legend onto the base screenshot.
4. **Player Behaviour Intelligence** (`Pandas` + `NumPy`): Deterministic statistical breakdown of avg destruction %, 3-star rate, recent trend, base-trait performance, strengths/weaknesses, and sample confidence.
5. **Strategic Memory & Failure Prevention**: Tag-similarity retrieval over past attacks and lessons learned, feeding warnings and winning patterns back into the Strategist and Critic.
6. **Village Progression & Upgrade Command Centre** (`Plotly`): Deterministic resource/builder/lab/TH constraint solver with war-window conflict detection, primary vs. alternative schedule comparison, and interactive Gantt timeline.
7. **Live War Room Control Dashboard** (`Streamlit`): Central dark-tactical command UI with live agent status cards, activity feed, debate comparison, human controls (`Approve`, `Revise`, `Reject`, `Pause`, `Resume`), and alerts.
8. **Plain-English Briefings & Pop-up Battle Companion**: Concise battle/progression briefings plus a pop-up `@st.dialog` execution checklist.

---

## Project Architecture
```text
warroom-ai/
├── backend/
│   ├── main.py                # FastAPI entrypoint & lifespan DB init/seed
│   ├── config.py              # Environment settings loader
│   ├── api/                   # battle.py, player.py, progression.py, agents.py
│   ├── agents/                # scout.py, strategist.py, critic.py, reviewer.py, workflow.py
│   ├── database/              # connection.py, models.py (9 SQLite tables), repository.py, seed.py
│   ├── schemas/               # Request/response Pydantic schemas
│   └── services/              # vision_service.py, blueprint_service.py, behaviour_service.py, memory_service.py, upgrade_service.py
├── frontend/
│   ├── app.py                 # Streamlit dashboard shell
│   └── components/            # sidebar.py, warroom_view.py, battle_view.py, player_view.py, progression_view.py, agent_panel.py, attack_map.py, timeline.py, briefing.py
├── shared/contracts.py        # Canonical Pydantic contracts
├── data/                      # sample_history.json, sample_bases/, game_data/upgrades_th13.json
├── uploads/                   # Validated uploads & generated attack blueprints
└── tests/                     # Phase 1–8 automated pytest suite
```

---

## Quick Start on Windows (Command Prompt)

### 1. Setup Environment
```bat
cd /d C:\Users\anany\OneDrive\Desktop\Jarvis
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
copy .env.example .env
```
*(Demo Mode is enabled by default via `WARROOM_DEMO_MODE=true`; no paid API keys are required.)*

### 2. Start FastAPI Backend (Terminal 1)
```bat
.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --reload
```
- Health Check: `http://127.0.0.1:8000/health`
- Interactive API Docs: `http://127.0.0.1:8000/docs`

### 3. Start Streamlit Dashboard (Terminal 2)
```bat
set PYTHONPATH=.
.venv\Scripts\python.exe -m streamlit run frontend/app.py --server.port 8501
```
- Open Dashboard: **`http://127.0.0.1:8501`**

### 4. Run All Automated Tests
```bat
.venv\Scripts\python.exe -m pytest -v
```

---

## 5-Minute Hackathon Demo Script
1. **War Room Overview**: Show live backend/SQLite link, seeded `Commander Nova (TH13)` stats, and upcoming war alerts.
2. **Battle Intelligence**: Select `TH13 Island Town Hall Base` → click **ANALYSE BASE** → inspect threats & unverified moat traps → optionally edit a coordinate & save.
3. **War Council Debate**: Select `Electro Dragon Spam` → click **LAUNCH WAR COUNCIL** → watch **Critic** object to spread spacing + single Infernos and **Strategist** revise to `Queen Charge Hybrid`.
4. **Annotated Attack Blueprint & Companion**: View the side-by-side OpenCV/Pillow blueprint with entry arrows, funnel zones, spell markers, and legend → click **Open Pop-up Battle Companion**.
5. **Player Intelligence & Memory**: Open **Player Intelligence** → inspect strengths/weaknesses & recorded lessons → log a new attack outcome and see metrics/memory update.
6. **Village Progression**: Open **Village Progression** → compare the war-safe Primary Schedule (0 hero conflicts) vs. the Alternative Schedule on the interactive Plotly Gantt timeline.

---

## Core API Endpoints
- **System:** `GET /health`, `GET /api/status`
- **Battle:** `GET /api/battle/sample-bases`, `POST /api/battle/analyse`, `PUT /api/battle/base/{base_id}/correct`, `POST /api/battle/generate-plan`, `GET /api/battle/{session_id}`, `GET /api/battle/{session_id}/blueprint`, `POST /api/battle/{session_id}/approve`, `POST /api/battle/{session_id}/reject`, `POST /api/battle/{session_id}/revise`
- **Agents:** `GET /api/agents/{session_id}/events`, `POST /api/agents/{session_id}/pause`, `POST /api/agents/{session_id}/resume`
- **Player:** `GET /api/player/{player_id}/profile`, `GET /api/player/{player_id}/history`, `GET /api/player/{player_id}/insights`, `POST /api/player/{player_id}/record-attack`
- **Progression:** `POST /api/progression/generate-plan`, `GET /api/progression/{player_id}`, `PUT /api/progression/{player_id}`, `GET /api/progression/{player_id}/wars`, `POST /api/progression/{player_id}/wars`
