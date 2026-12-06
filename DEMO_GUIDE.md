# MemoryMesh — Live Demonstration Guide

Complete runbook for launching, presenting, verifying, troubleshooting, and resetting the **Project Atlas** live demonstration without modifying the primary workspace database (`memorymesh.db`).

---

## 1. Project Overview

**MemoryMesh** is a temporal, provenance-tracked, conflict-aware long-term AI memory system. Instead of overwriting facts when new information arrives, MemoryMesh preserves an append-only audit trail in SQLite, detects duplicate corroboration vs. genuine contradictions, manages temporal validity intervals, and answers questions strictly from verified memory records and source citations.

---

## 2. Architecture Summary

- **Authoritative Store (`SQLite`)**: Persists `entities`, `sources`, `memories`, `memory_relations`, `memory_operations`, `memory_conflicts`, `retrieval_logs`, `chat_conversations`, and `chat_messages`.
- **Semantic + Structured Retrieval (`FAISS` + `SQLite`)**: Combines vector similarity (`all-MiniLM-L6-v2`) with structured SQLite entity/attribute/context matching and `[valid_from, valid_to)` temporal filtering.
- **Knowledge Graph (`NetworkX`)**: Models `ENTITY`, `MEMORY`, `CONTEXT`, `SOURCE`, and `CONFLICT` nodes and provenance/supersession edges.
- **LLM Reasoning (`Gemini API` via `google-genai`)**: Extracts structured claims, evaluates contradiction pairs, parses temporal query intent, and generates grounded answers backed by strict evidence validation. Includes an explicit offline rule-engine fallback when `GEMINI_API_KEY` is unavailable or `MEMORYMESH_DISABLE_GEMINI=1` is set.
- **Frontend (`React` + `Vite` + `Tailwind CSS` + `React Flow`)**: Six lazy-loaded workspace views (`/chat`, `/input`, `/memories`, `/conflicts`, `/timeline`, `/graph`) with URL-persisted state, native `<dialog>` provenance/confirmation modals, `Ctrl+K` / `Cmd+K` Command Palette, and top-layer toast notifications.

---

## 3. Prerequisites

- Python virtual environment at `.venv` with `requirements.txt` installed.
- Node.js + `npm` with `frontend/node_modules` installed (`npm --prefix frontend install`).
- Local `.env` file copied from `.env.example`:
  - `GEMINI_API_KEY=<your-key-here>` (never commit `.env` or print keys into terminal logs).
  - `GEMINI_MODEL` configured in `.env` (verified live on `gemini-3.5-flash-lite`).

---

## 4. Startup & Verification Instructions

### Option A — Simplified PowerShell Startup (Recommended for Live Demo)

Run backend and frontend in two separate PowerShell terminals so logs and restarts remain independent.

**Terminal 1 — Backend (isolated Project Atlas demo DB):**

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\start_backend.ps1 -DemoDb
```

To force a clean wipe and rebuild of `data/demo_atlas.db` before starting:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\start_backend.ps1 -ResetDemo
```

**Terminal 2 — Frontend (Vite dev server):**

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\start_frontend.ps1
```

### Option B — Manual Step-by-Step Startup

**Terminal 1 — Activate venv and start Flask against the demo DB:**

```powershell
.\.venv\Scripts\Activate.ps1
$env:DATABASE_URL = "sqlite:///data/demo_atlas.db"
$env:FAISS_INDEX_PATH = "data/demo_atlas_faiss"
python -m backend.app
```

**Terminal 2 — Start Vite frontend:**

```powershell
cd frontend
npm run dev
```

### Health, Connectivity & Active Database Check

Open a third PowerShell terminal and run:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\check_demo_health.ps1
```

Or check endpoints manually:

```powershell
Invoke-RestMethod http://127.0.0.1:5000/api/health
Invoke-RestMethod http://127.0.0.1:5000/api/analytics
Invoke-RestMethod http://127.0.0.1:5000/api/entities
```

Confirm:
- `status` is `ok`, `llm_enabled` is `True` (for live Gemini demo), `database` is `sqlite`.
- `analytics.total_memories` is `4`, `unresolved_conflicts` is `0`, and `entities` contains only `Project Atlas`.
- Open `http://localhost:5173` in Chrome/Edge (`Ctrl+K` opens the Command Palette anytime).

---

## 5. Repeatable Demo Database Initialization

Initialize (or idempotently verify) the separate demo database (`data/demo_atlas.db` + `data/demo_atlas_faiss`) without touching root `memorymesh.db`:

```powershell
# Clean reset and seed initial 4 Project Atlas facts:
.\.venv\Scripts\python.exe -m backend.scripts.init_atlas_demo --reset

# Re-running without --reset checks existing Project Atlas records and skips duplicates:
.\.venv\Scripts\python.exe -m backend.scripts.init_atlas_demo
```

Seeded initial text (`source_name = "Atlas Kickoff Note"`):

> `"Project Atlas uses Python as its primary programming language. It uses PostgreSQL as its database. The backend framework is Flask. Rahul is the project lead."`

The Priya leadership change is intentionally excluded from initialization so it is demonstrated live.

---

## 6. Live Demonstration Script (13 Steps)

| Step | Action / Input | Expected Output |
| :--- | :--- | :--- |
| **1. Open Workspace** | Open `http://localhost:5173/chat`. | Header shows `Memories 4 \| Active 4 \| Historical 0 \| Conflicts 0`. |
| **2. Ask Language** | Ask: `Which programming language does Project Atlas use?` | Answer states **Python**, citing `Project Atlas: primary_programming_language = Python` (`ACTIVE`) and `Atlas Kickoff Note`. |
| **3. Ask Database** | Ask: `Which database does Project Atlas use?` | Answer states **PostgreSQL**, citing `Project Atlas: database = PostgreSQL`. |
| **4. Ask Lead** | Ask: `Who leads Project Atlas?` | Answer states **Rahul**, citing `Project Atlas: project_lead = Rahul`. |
| **5. Add Corroboration** | Go to **Add Memory** (`/input`), set Source Name `Atlas Team Sync`, submit: `Rahul leads Project Atlas.` | — |
| **6. Verify Duplicate Recognition** | Inspect **Resolution Decision** and top telemetry bar. | Action is **COEXIST** (`Corroborates existing memory with additional source provenance`). `Conflicts` stays `0`; entity count remains `1` (no duplicate entity). |
| **7. Add Leadership Change** | On `/input`, set Source Name `Atlas Leadership Update`, submit: `Priya is now the project lead of Project Atlas.` | — |
| **8. Show Genuine Conflict** | Observe **Resolution Decision** and **Conflicts** badge. | Action is **FLAG** (`VALUE_CONTRADICTION`) comparing Rahul and Priya. *(Note: If Gemini classifies `"is now"` as an explicit `UPDATE`, it auto-closes Rahul to `HISTORICAL`. To reliably trigger manual `FLAG` during practice or live Q&A, you may omit `"now"`: `"Priya is the project lead of Project Atlas."`)* |
| **9. Resolve in Favor of Priya** | Open **Conflict Resolution** (`/conflicts`). Inspect Claim A (`Rahul`) and Claim B (`Priya`) + source quotes. Click **Keep Claim B (Supersede A)** -> confirm modal. If two conflict cards exist (one per corroborated `Rahul` record), resolve all remaining `Rahul` conflict cards with **Keep Claim B**. | Both `Rahul` records transition to `HISTORICAL`; `Priya` becomes `ACTIVE`; `Conflicts` badge drops to `0`; switching filter to **All Conflicts** shows `RESOLVED_KEEP_B`. |
| **10. Ask Original Lead** | Return to **Memory Chat** (`/chat`). Ask: `Who was the original project lead of Project Atlas?` | Intent shows `historical`; answer states **Rahul** with `[valid_to]` close timestamps and historical evidence. |
| **11. Ask Current Lead** | Ask: `Who currently leads Project Atlas?` | Intent shows `current`; answer states **Priya** citing `Atlas Leadership Update`. |
| **12. Provenance Inspection** | Expand **Evidence & Sources** under the answer, then open **Memory Explorer** (`/memories`) -> click **Provenance** on `Priya` (`ACTIVE`) and `Rahul` (`HISTORICAL`). | Native audit modal displays source quote, validity interval, `FLAG` / `UPDATE` operation log, and graph relations. |
| **13. Timeline & Graph** | Open **Timeline** (`/timeline`) and **Knowledge Graph** (`/graph`). Click `Project Atlas` node on the graph. | Timeline separates `HISTORICAL` (`Rahul`) from `ACTIVE` (`Priya`) under `project_lead`. Graph displays node neighborhood and clickable connected edges (`Open Timeline` / `Filter Explorer`). |

---

## 7. Fallback Plan & Reliability Playbook

> **Strict Demo Rule:** Never present offline rule-engine output, stubbed responses, or fallback database snapshots as live Gemini API inference. If a fallback is used during the presentation, state clearly to the audience which mode is active (`llm_enabled: false` / pre-verified snapshot).

| Scenario | Recovery / Behavior | Verified Command or Action |
| :--- | :--- | :--- |
| **Gemini API Unavailable** | Run with deterministic rule-engine fallback (`llm_enabled: false`). Ingestion & temporal QA continue without crashing. | `powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\start_backend.ps1 -DemoDb -OfflineRuleEngine` |
| **Gemini Rate Limit (429) or Timeout** | UI shows clear `ErrorBanner` without leaking tracebacks or losing chat draft (`60s` request budget). | Wait 10–15 seconds and click **Ask MemoryMesh** / **Extract & Resolve Memory** again, or click **Retry**. |
| **Network Outage Mid-Demo (Verified Snapshot Fallback)** | Switch immediately to the pre-verified post-Step-13 database snapshot (`data/demo_atlas_fallback.db`) or saved Stage 4/5 screenshots. | Set `$env:DATABASE_URL="sqlite:///data/demo_atlas_fallback.db"; $env:FAISS_INDEX_PATH="data/demo_atlas_fallback_faiss"` and start `python -m backend.app`. |
| **Empty Database** | All 6 views display clean empty states with actionable prompts (`Add Memory`, `New Chat`). | Seed anytime with `.\.venv\Scripts\python.exe -m backend.scripts.init_atlas_demo --reset`. |
| **Backend Restart / Browser Refresh** | SQLite persistence preserves all entities, memories, conflicts, chat conversations, and message history; URL query params preserve active route and filters. | Restart Flask (`start_backend.ps1 -DemoDb`) and refresh the browser (`F5`). |

---

## 8. Troubleshooting

- **`llm_enabled: false` unexpectedly:** Verify `GEMINI_API_KEY` is set in `.env` and `MEMORYMESH_DISABLE_GEMINI` is not set in your current terminal (`Remove-Item Env:\MEMORYMESH_DISABLE_GEMINI -ErrorAction SilentlyContinue`).
- **Two conflict cards appear for Rahul:** This is expected if Step 5 (`"Rahul leads Project Atlas."`) created a corroborating `COEXIST` memory row (`Atlas Team Sync`) alongside `Atlas Kickoff Note`. Resolve both cards in Step 9 so every `Rahul` claim transitions cleanly to `HISTORICAL`.
- **Frontend shows `Backend Offline`:** Confirm Flask is listening on `http://127.0.0.1:5000/api/health` and Vite dev proxy in `frontend/vite.config.js` points to `http://127.0.0.1:5000`.
- **Port 5000 already in use:** Stop the older Python/Flask process before launching `start_backend.ps1`.

---

## 9. Reset Procedure

To reset the live demo back to the clean 4-fact Project Atlas state between rehearsals or after a presentation:

```powershell
# 1. Stop the running Flask backend (Ctrl+C in Terminal 1)
# 2. Reset and re-seed data/demo_atlas.db cleanly:
.\.venv\Scripts\python.exe -m backend.scripts.init_atlas_demo --reset

# 3. Verify counts (should be total_memories=4, total_entities=1, unresolved_conflicts=0):
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\start_backend.ps1 -DemoDb
```

Root `memorymesh.db` remains untouched throughout initialization, live demo runs, and resets. A pre-Stage-5 backup is also preserved at `data/backups/memorymesh_pre_stage5.db.bak`.
