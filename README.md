# WARROOM AI

Adaptive, multi-agent strategic command centre for Clash of Clans (Hackathon MVP).

> **Boundary Notice:** WARROOM AI is a tactical companion only. It never automates troop deployment or interacts directly with the Clash of Clans game client.

## Phase 1 — Foundation Setup (Windows)

### 1. Prerequisites
- Python 3.11+ (ensure `python` is installed and on `PATH`, not only the Windows Store alias)

### 2. Create Virtual Environment & Install Dependencies
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
```

### 3. Run FastAPI Backend (Terminal 1)
```powershell
uvicorn backend.main:app --host 127.0.0.1 --port 8000 --reload
```
Health check: `http://127.0.0.1:8000/health`  
API docs: `http://127.0.0.1:8000/docs`

### 4. Run Streamlit Frontend (Terminal 2)
```powershell
$env:PYTHONPATH = "."
streamlit run frontend/app.py --server.port 8501
```
Dashboard URL: `http://127.0.0.1:8501`

### 5. Run Phase 1 Tests
```powershell
pytest -v
```
