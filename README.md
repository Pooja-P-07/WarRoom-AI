# WARROOM AI – Explainable Multi-Agent Strategic Companion for Clash of Clans

> An explainable, human-in-the-loop strategic command dashboard combining vision-assisted base analysis, bounded multi-agent debate, statistical player analytics, and war-aware upgrade scheduling.

---

## Problem Statement

Clash of Clans players planning Clan War and ranked attacks face recurring decision bottlenecks:

- **Complex base layouts:** Extracting overlapping defensive coverage, compartment pathing, and trap risks from a base layout under time pressure is error-prone.
- **Strategy selection:** Matching an army to a specific layout requires balancing troop levels, spell slots, hero availability, and housing capacity.
- **Personalisation gap:** Meta strategies frequently fail when they do not align with an individual player's proven execution strengths and past outcomes.
- **Lack of explainability:** Players need clear justification for *why* an entry angle, funnel, and spell sequence are chosen—and what risks remain.
- **Execution translation:** High-level text advice is hard to apply mid-battle without ordered, step-by-step deployment cues.

Generic AI chatbots and static strategy guides fall short because they are ungrounded in the target base coordinates, do not enforce army or upgrade constraints deterministically, rarely expose counter-arguments, and do not adapt to a player's recorded history.

---

## Proposed Solution

**Core Loop:** **Analyse → Debate → Decide → Execute → Learn**

WARROOM AI addresses these gaps in a modular Python prototype (supported by `WARROOM_DEMO_MODE=true` for offline/sample execution):

- **Computer vision-assisted base analysis:** Validates uploaded screenshots (`OpenCV` + `Pillow`), optionally queries a vision-capable OpenAI-compatible LLM, maps defensive structures, threat zones, and uncertain observations, and allows manual coordinate correction.
- **Specialised debating agents:** A bounded `LangGraph` workflow runs specialised roles to propose, audit, revise, and finalise attack plans instead of relying on single-prompt generation.
- **Player behaviour analytics:** Computes deterministic statistics (`Pandas` + `NumPy`) and retrieves similar historical lessons (`memory_records`) to personalise strategy selection.
- **Explainable recommendations:** Surfaces supporting reasoning, structured `Critic` objections with severity, strategy revisions, and unresolved risk warnings.
- **Annotated attack blueprints:** Renders entry arrows, funnel zones, spell markers, threat rings, unverified warnings, and a legend onto the base screenshot.
- **Interactive Battle Companion pop-up:** Converts the approved plan into an in-application `@st.dialog` checklist for manual execution.
- **Village progression scheduling:** Solves builder, laboratory, resource, and war-window constraints deterministically and visualises primary vs. alternative schedules with `Plotly`.

---

## System Architecture

| Layer | Responsibility | Implementation Details |
| :--- | :--- | :--- |
| **Frontend** | Streamlit dark tactical dashboard (`frontend/app.py`) and `@st.dialog` Battle Companion (`frontend/components/briefing.py`) | Active 4-view UI (`warroom_view`, `battle_view`, `player_view`, `progression_view`); an early React/Vite/Tailwind scaffold (`package.json`, `src/index.css`) is also present in the repo *(planned UI migration)* |
| **Backend** | FastAPI REST API (`backend/main.py`) with routers in `backend/api/` (`battle`, `player`, `progression`, `agents`) | Validates requests/responses via `shared/contracts.py` and `backend/schemas/` |
| **AI Orchestration** | `LangGraph` `StateGraph` (`backend/agents/workflow.py`) | Enforces bounded debate (`MAX_REVISIONS = 1`) and emits persisted `AgentEvent` telemetry |
| **AI Intelligence** | Configurable OpenAI-compatible `/chat/completions` adapter (`backend/agents/llm_client.py`) and vision service | Uses structured JSON outputs with deterministic fallback when `WARROOM_DEMO_MODE=true` or unconfigured |
| **Personalisation** | Rule-based & statistical analytics (`behaviour_service.py`) and tag-similarity memory (`memory_service.py`) | Evaluates historical outcomes without ML black-box inference |
| **Image Processing** | `Pillow` and `OpenCV` (`vision_service.py`, `blueprint_service.py`) | Screenshot validation, preprocessing, and coordinate-grounded tactical overlays |
| **Database** | SQLite (`warroom.db`) via SQLAlchemy 2.x (`backend/database/`) | 9 tables (`players`, `attacks`, `player_metrics`, `base_analyses`, `attack_plans`, `agent_events`, `upgrade_tasks`, `war_schedules`, `memory_records`) auto-initialized and seeded on startup |

```mermaid
flowchart LR
    UI["Streamlit Dashboard & Battle Companion (frontend/)"] -->|"HTTP / JSON (httpx)"| API["FastAPI REST API (backend/main.py)"]
    API -->|"LangGraph StateGraph"| ORC["War Council Agents (backend/agents/)"]
    API -->|"Vision, Behaviour, Memory & Upgrade Services"| SRV["Domain Services (backend/services/)"]
    ORC -->|"JSON Completions / Demo Fallback"| LLM["Configurable LLM & Vision API"]
    SRV -->|"OpenCV / Pillow / Pandas"| LLM
    API -->|"SQLAlchemy ORM"| DB[("SQLite: warroom.db")]
    SRV -->|"Read / Persist"| DB
```

---

## Multi-Agent Workflow

WARROOM AI uses a bounded `LangGraph` workflow with structured Pydantic schemas (`shared/contracts.py`) and a maximum revision cap (`MAX_REVISIONS = 1`) to prevent infinite debate loops.

| Agent | Responsibility |
| :--- | :--- |
| **Scout** | Extracts key defensive structures, threat zones, attack opportunities, and uncertain detections from `BaseAnalysis` |
| **Strategist** | Generates a personalised attack proposal using base intelligence, army capacity, player metrics, and retrieved memory lessons |
| **Critic** | Audits the proposal against housing-capacity constraints, spread/trap threats, and historical failure lessons, raising structured `CriticObjection` items |
| **Counter-Strategist** *(planned)* | Planned dedicated role to propose a competing alternative strategy; *currently implemented as **Chief Reviewer** (`reviewer.py`), which audits the initial proposal, critic objections, and revised proposal into `FinalAttackPlan`* |

**Implemented Flow (`backend/agents/workflow.py`):**

`Base Analysis → Scout → Strategist Proposal → Critic Objections → Strategist Revision (bounded) → Chief Reviewer → Final Recommendation`

*(Planned extension: `Base Analysis → Strategy Proposal → Alternative Proposal (Counter-Strategist) → Criticism → Rebuttal and Revision → Final Recommendation`.)*

---

## Explainability and Personalisation

- **Evidence-backed recommendations:** Every `FinalAttackPlan` preserves the initial proposal, structured `CriticObjection` records (issue, severity, evidence), the revised proposal, decision explanation, and unresolved risks.
- **Explicit uncertainty handling:** Low-confidence or occluded detections are stored as `UncertainObservation` items and rendered separately from verified structures; players can correct coordinates via `PUT /api/battle/base/{base_id}/correct`.
- **Player profile & statistical indicators:** `behaviour_service.py` computes attack count, average destruction %, three-star rate, recent trend (comparing the newest 3 attacks against overall mean when 4+ attacks exist), strategy breakdown, base-trait performance, strengths/weaknesses, and a sample-size `confidence` label (`low`, `medium`, `high`).
- **Methodological boundary:** Personalisation uses deterministic rules, recorded battle metrics, and tag-similarity memory retrieval (`memory_service.py`). It never claims to infer a player's emotions, personality, or psychological mindset.

---

## Battle Companion

Once a strategy is generated, clicking **Open Pop-up Battle Companion** in `frontend/components/briefing.py` or `battle_view.py` opens an in-application `@st.dialog` execution guide containing:

- **Current action & deployment instructions:** Army and spell loadout counts alongside an interactive phase-by-phase checklist (Scout check, Funnel steps, Execution steps, Spell cues) and unverified trap warnings.
- **Annotated base reference:** Displayed in the adjacent Battle Intelligence / War Room tactical map view (`GET /api/battle/{session_id}/blueprint`).
- **Workflow pause & step progression:** War Council execution supports backend pause/resume (`POST /api/agents/{session_id}/pause` and `/resume`), while interactive step-by-step Previous/Next pagination, progress bar tracking, and pop-up pause controls inside the companion modal are *planned enhancements*.

> **Companion Boundary:** This interface is strictly an advisory manual checklist. Approving a plan or pausing the dashboard never deploys troops or controls Clash of Clans.

---

## Technology Stack

| Layer | Technologies Used / Configured |
| :--- | :--- |
| **Frontend** | Streamlit (`app.py`, `@st.dialog`), `httpx` *(plus an early React 18 / Vite / Tailwind / Recharts scaffold in `package.json`)* |
| **Backend** | Python, FastAPI, Uvicorn, Pydantic v2, `python-dotenv` |
| **AI & Orchestration** | `LangGraph` (`StateGraph`), OpenAI-compatible `/chat/completions` client via `httpx` (`openai` SDK optional) |
| **Vision & Image Processing** | `OpenCV` (`opencv-python-headless`), `Pillow` |
| **Database** | SQLite (`warroom.db`), SQLAlchemy 2.x |
| **Analytics & Visualisation** | `Pandas`, `NumPy`, `Plotly` (Gantt builder/lab/war timeline) |
| **Testing** | `pytest` (Phase 1–8 unit and end-to-end integration tests) |

---

## System Workflow

```mermaid
flowchart TD
    A["Player Input (Screenshot, Army, Resources)"] --> B["Player & Base Data Collection"]
    B --> C["Enemy Base Analysis (OpenCV / Vision LLM / Fixtures)"]
    B --> D["Player Behaviour Analysis (Pandas / NumPy / Memory)"]
    C --> E["Multi-Agent War Council Debate (LangGraph)"]
    D --> E
    E --> F["Final Strategy Selection (Chief Reviewer)"]
    F --> G["Explainability & Plain-English Briefing"]
    G --> H["Annotated Attack Blueprint (OpenCV / Pillow)"]
    H --> I["In-App Battle Companion Checklist"]
    I --> J["Manual Outcome Recording & Memory Update"]
    J -.->|"Updates Future Context"| D
```

---

## Input and Output

Sample/demo mode (`WARROOM_DEMO_MODE=true`) is enabled by default with TH13 base fixtures (`data/sample_bases/`), sample attack history (`data/sample_history.json`), and TH13 upgrade data (`data/game_data/upgrades_th13.json`) when external LLM or Clash of Clans API keys are absent.

| Input | Processing | Output |
| :--- | :--- | :--- |
| Base screenshot (`.png`/`.jpg`/`.webp`) | Image validation, preprocessing, vision/fixture extraction | Defensive structures, coordinates, threats & uncertainties (`BaseAnalysis`) |
| Player profile & TH level | DB lookup & optional Clash of Clans API config | Capability profile (`PlayerProfile`) |
| Recorded attack history | Deterministic statistical aggregation & tag matching | Destruction/3-star metrics, trends & memory lessons |
| Army capacity & preference | Constraint auditing in Strategist & Critic nodes | Feasible `AttackProposal` |
| Agent proposals & objections | Bounded `LangGraph` debate & review | `FinalAttackPlan` with decision explanation & risks |
| Final strategy & base coords | `OpenCV` / `Pillow` overlay rendering | Annotated attack blueprint PNG (`/api/battle/{session_id}/blueprint`) |
| Approved plan | Checklist transformation in `briefing.py` | Numbered execution checklist inside `@st.dialog` Companion |

---

## Setup and Execution

### 1. Clone the Repository
```powershell
git clone https://github.com/Pooja-P-07/WarRoom-AI.git
cd WarRoom-AI
```

### 2. Install Dependencies (Windows PowerShell)
```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

### 3. Configure Environment Variables
```powershell
Copy-Item .env.example .env
```
By default, `.env.example` runs in `WARROOM_DEMO_MODE=true` using `sqlite:///./warroom.db`, backend `127.0.0.1:8000`, and `LLM_PROVIDER=none`. Optionally set `LLM_PROVIDER`, `LLM_API_KEY`, `LLM_MODEL`, `LLM_BASE_URL`, or `COC_API_TOKEN`.

### 4. Start the FastAPI Backend (Terminal 1)
```powershell
.\.venv\Scripts\uvicorn.exe backend.main:app --host 127.0.0.1 --port 8000 --reload
```
- Health check: `http://127.0.0.1:8000/health` | API docs: `http://127.0.0.1:8000/docs`

### 5. Start the Streamlit Frontend (Terminal 2)
```powershell
$env:PYTHONPATH = "."
.\.venv\Scripts\streamlit.exe run frontend/app.py --server.port 8501
```
- Dashboard URL: `http://127.0.0.1:8501`

### 6. Run Automated Tests
```powershell
.\.venv\Scripts\pytest.exe -v
```

---

## Project Scope and Limitations

- **No automated gameplay:** Does not deploy troops, inject taps, or control the Clash of Clans client.
- **No continuous screen streaming:** Analyses manually uploaded screenshots or built-in sample fixtures only.
- **No custom model training:** Uses pretrained/configured vision-LLM APIs and deterministic Python analytics rather than training custom CV or ML models.
- **Vision accuracy limits:** Structure detection quality depends on screenshot clarity and the configured LLM/vision provider; uncertain items require human review.
- **Data-dependent personalisation:** Statistical trends and confidence ratings depend on the quantity and accuracy of recorded attack history.
- **In-app companion only:** The Battle Companion is an in-application Streamlit `@st.dialog` modal, not a system-wide Android floating overlay.
