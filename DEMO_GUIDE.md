# MemoryMesh — Project Atlas Live Demonstration Guide

Step-by-step runbook for initializing, launching, demonstrating, troubleshooting, and resetting the **Project Atlas** demonstration from a fresh clone without modifying your primary workspace database (`memorymesh.db`).

> **Fresh Clone Notice:** The public repository does **not** include prebuilt SQLite databases or FAISS indexes (`data/` and `*.db` are gitignored). A fresh clone starts with no databases on disk — run the initialization step below before starting the walkthrough so `data/demo_atlas.db` contains the clean 4-memory baseline.

---

## 1. Demo Overview & Database Separation

**Project Atlas** is a reproducible demonstration dataset showing how MemoryMesh preserves history, consolidates corroborating claims without duplication, isolates environments, resolves contradictions, and answers grounded questions with source provenance.

- **Primary workspace database (`memorymesh.db`)**: Default database configured in `.env.example` (`DATABASE_URL=sqlite:///memorymesh.db`). Never modified by demo scripts (`backend/scripts/init_atlas_demo.py` explicitly rejects `memorymesh.db` as a target).
- **Isolated demo database (`data/demo_atlas.db` + `data/demo_atlas_faiss/`)**: Created locally by `backend.scripts.init_atlas_demo` or `scripts/start_backend.ps1 -DemoDb`.
- **Local-only snapshots & backups**: Optional rehearsal snapshots (such as a local `data/demo_atlas_fallback.db` or `data/backups/` copy) are local-only artifacts created on a presenter's machine and are **not** shipped in the GitHub repository.

---

## 2. Prerequisites

- **Python 3.11+** with a virtual environment at `.venv` and `pip install -r requirements.txt` installed.
- **Node.js 18+ & npm** with frontend dependencies installed (`npm --prefix frontend install`).
- **Environment file**: Copy `.env.example` to `.env`:
  - Set `GEMINI_API_KEY` for live Gemini reasoning (`GEMINI_MODEL` defaults to `gemini-3.6-flash` in `backend/config.py` / `.env.example`, or any supported Gemini model ID).
  - Leave `GEMINI_API_KEY` empty (or set `MEMORYMESH_DISABLE_GEMINI=1`) to run with the deterministic offline rule-engine fallback.

---

## 3. Initialize & Start from a Fresh Clone

### Step A: Initialize the Clean 4-Memory Demo Database

Run the demo initializer to seed `data/demo_atlas.db` and `data/demo_atlas_faiss/` with the initial 4 facts from `Atlas Kickoff Note`:

```bash
# Windows (.venv)
.\.venv\Scripts\python.exe -m backend.scripts.init_atlas_demo --reset

# Linux / macOS
python -m backend.scripts.init_atlas_demo --reset
```

Seeded baseline text (`source_type = "official_report"`, `source_name = "Atlas Kickoff Note"`):

> `"Project Atlas uses Python as its primary programming language. It uses PostgreSQL as its database. The backend framework is Flask. Rahul is the project lead."`

- Expected initial counts: **`Memories: 4`**, **`Active: 4`**, **`Historical: 0`**, **`Conflicts: 0`**, **`Entities: 1` (`Project Atlas`)**.
- Re-running without `--reset` verifies existing records without duplicating them.
- Add `--offline-rule-engine` if seeding without a `GEMINI_API_KEY`.

> **Database Reset Warning:** `--reset` and `-ResetDemo` permanently delete and recreate `data/demo_atlas.db` and `data/demo_atlas_faiss/`. Do **not** run `--reset` during a live presentation unless you intentionally want to wipe all ingested demo steps back to the 4-memory baseline. Root `memorymesh.db` is never touched.

### Step B: Start Backend & Frontend

#### Option 1 — Windows PowerShell Scripts (Recommended on Windows)

Run in two separate PowerShell terminals:

```powershell
# Terminal 1 — Backend on http://127.0.0.1:5000 using isolated data/demo_atlas.db
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\start_backend.ps1 -DemoDb
```

*(Pass `-ResetDemo` instead of `-DemoDb` only when you want to wipe and re-seed `data/demo_atlas.db` before booting.)*

```powershell
# Terminal 2 — Vite Frontend on http://localhost:5173 (proxies /api/* to 127.0.0.1:5000)
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\start_frontend.ps1
```

#### Option 2 — Cross-Platform Manual Startup (Windows / Linux / macOS)

```bash
# Terminal 1 — Backend (http://127.0.0.1:5000)
# Linux / macOS:
export DATABASE_URL="sqlite:///data/demo_atlas.db"
export FAISS_INDEX_PATH="data/demo_atlas_faiss"
python -m backend.app

# Windows PowerShell:
# $env:DATABASE_URL = "sqlite:///data/demo_atlas.db"
# $env:FAISS_INDEX_PATH = "data/demo_atlas_faiss"
# .\.venv\Scripts\python.exe -m backend.app
```

```bash
# Terminal 2 — Frontend (http://localhost:5173)
cd frontend
npm run dev
```

### Step C: Verify Health & Baseline Counts

On Windows:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\check_demo_health.ps1
```

Or via HTTP from any platform:

- `GET http://127.0.0.1:5000/api/health` -> `status: "ok"`, `database: "sqlite"`
- `GET http://127.0.0.1:5000/api/analytics` -> `total_memories: 4`, `active_memories: 4`, `unresolved_conflicts: 0`
- `GET http://127.0.0.1:5000/api/entities` -> `Project Atlas`

Open **`http://localhost:5173`** (`Ctrl+K` / `Cmd+K` opens the Command Palette on any route).

---

## 4. Live Demonstration Walkthrough (13 Steps)

| Step | Action / Input | Expected Output |
| :--- | :--- | :--- |
| **1. Open Workspace** | Open `http://localhost:5173/chat`. | Single sidebar shows navigation + `Your Chats`. Top telemetry shows `Memories 4 · Active 4 · Historical 0 · Conflicts 0`. |
| **2. Ask Language** | Ask: `Which programming language does Project Atlas use?` | Answers **Python**, citing `Project Atlas: primary_programming_language = Python` (`ACTIVE`) and `Atlas Kickoff Note`. |
| **3. Ask Database** | Ask: `Which database does Project Atlas use?` | Answers **PostgreSQL**, citing `Project Atlas: database = PostgreSQL`. |
| **4. Ask Lead** | Ask: `Who leads Project Atlas?` | Answers **Rahul**, citing `Project Atlas: project_lead = Rahul`. |
| **5. Add Corroboration** | Open **Add Memory** (`/input`), set Source Name `Atlas Team Sync`, submit: `Rahul leads Project Atlas.` | — |
| **6. Verify Duplicate Consolidation** | Inspect **Resolution Decision** and header telemetry. | Action is **COEXIST** (`corroborated_existing: true`) — consolidates onto the canonical `Rahul` memory without creating a duplicate active row. `Memories` stays `4`, `Conflicts` stays `0`, entity count remains `1`, and `Atlas Team Sync` is linked as a corroborating source. |
| **7. Add Leadership Change** | On `/input`, set Source Name `Atlas Leadership Update`, submit: `Priya is now the project lead of Project Atlas.` | — |
| **8. Inspect Conflict Detection** | Observe **Resolution Decision** and **Conflicts** badge. | Surfaces **FLAG** (`VALUE_CONTRADICTION`) comparing `Rahul` and `Priya`. *(Note: If Gemini classifies `"is now"` as an explicit `UPDATE`, it auto-closes `Rahul` to `HISTORICAL`. To demonstrate manual **Conflict Resolution** reliably, submit `"Priya is the project lead of Project Atlas."`)* |
| **9. Resolve in Favor of Priya** | Open **Conflict Resolution** (`/conflicts`). Compare Claim A (`Rahul`) and Claim B (`Priya`). Click **Keep Claim B (Supersede A)** -> confirm modal. | `Rahul` transitions to `HISTORICAL`; `Priya` becomes `ACTIVE`; `Conflicts` badge drops to `0`; **All Conflicts** filter shows `RESOLVED_KEEP_B`. |
| **10. Ask Original Lead** | Return to **Memory Chat** (`/chat`). Ask: `Who was the original project lead of Project Atlas?` | Intent shows `historical`; answer states **Rahul** citing historical validity (`valid_to`) and original source. |
| **11. Ask Current Lead** | Ask: `Who currently leads Project Atlas?` | Intent shows `current`; answer states **Priya** citing `Atlas Leadership Update`. |
| **12. Inspect Provenance** | Expand **Evidence & Sources** under the answer, then open **Memory Explorer** (`/memories`) -> click **Provenance** on `Priya` (`ACTIVE`) and `Rahul` (`HISTORICAL`). | Audit modal displays primary source quote, **Corroborating Sources** (`Atlas Team Sync` on `Rahul`), validity interval, operation log (`COEXIST`, `FLAG`, resolution), and graph relations. |
| **13. Explore Context, Abstention & Graph** | *(Optional)* Ingest production vs. staging facts (`"Its production environment uses PostgreSQL, while its staging environment uses SQLite."`), ask an ungrounded question (`"What is the project budget?"`) to verify abstention, and inspect **Timeline** (`/timeline`) + **Knowledge Graph** (`/graph`). | Production and staging remain distinct context-scoped facts; ungrounded questions abstain with confidence `0.00`; Timeline separates `HISTORICAL` vs `ACTIVE`; Graph renders connected nodes and edges. |

---

## 5. Offline Fallback & Reliability Notes

> **Transparency Rule:** Never present deterministic offline rule-engine output as live Gemini inference. Always note clearly when running in offline mode (`llm_enabled: false`).

| Scenario | Behavior / Recovery | Command |
| :--- | :--- | :--- |
| **Gemini API Unavailable / No Key** | Deterministic rule-engine fallback (`llm_enabled: false`) handles extraction, contradiction detection, and grounded QA offline. | `powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\start_backend.ps1 -DemoDb -OfflineRuleEngine` (or set `MEMORYMESH_DISABLE_GEMINI=1`) |
| **Rate Limit (429) or Timeout** | UI renders a non-destructive `ErrorBanner` without losing your input draft or chat history. | Wait briefly and retry the request. |
| **Empty Database on Fresh Clone** | All views display empty-state guidance until initialized or populated. | Run `python -m backend.scripts.init_atlas_demo --reset`. |
| **Browser Refresh / Restart** | SQLite persists all entities, memories, conflicts, and chat conversations (`Your Chats`); URL parameters preserve active route and filters. | Restart backend if needed and refresh the browser. |

---

## 6. Troubleshooting

- **`llm_enabled: false` unexpectedly:** Verify `GEMINI_API_KEY` is set in `.env` and `MEMORYMESH_DISABLE_GEMINI` is unset in your shell (`Remove-Item Env:\MEMORYMESH_DISABLE_GEMINI -ErrorAction SilentlyContinue`).
- **Frontend shows `Offline` or API errors:** Confirm Flask is listening on `http://127.0.0.1:5000/api/health` and Vite dev server is running on `http://localhost:5173` (or check if port `5173` was already bound by another process).
- **Port 5000 already in use:** Stop the existing Python/Flask process before starting `backend.app` or `scripts/start_backend.ps1`.
- **Single-row corroboration expectation:** Because `SAME_FACT` corroborations (`Atlas Team Sync`) consolidate onto the canonical `Atlas Kickoff Note` record, Step 9 produces a single conflict card (`Rahul` vs. `Priya`) while keeping both sources visible under **Provenance**.

---

## 7. Resetting Back to Clean Baseline

Between rehearsals or after a presentation:

```bash
# Stop the running Flask backend, then re-seed data/demo_atlas.db cleanly:
python -m backend.scripts.init_atlas_demo --reset
```

Root `memorymesh.db` remains completely untouched.
