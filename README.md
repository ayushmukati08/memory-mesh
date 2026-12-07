# MemoryMesh — Conflict-Aware Long-Term AI Memory

**Memory that evolves. Context that matters. Answers you can trust.**

> **Hackathon:** SpectoV National Hackathon · **Track:** Artificial Intelligence · **Problem ID:** `SNH-AI-03` ([Official Problem Statement](https://snh.hiringspectov.com/tracks/ai/))
> **Challenge:** Conflict-Aware Long-Term AI Memory · **Demo Walkthrough:** [DEMO_GUIDE.md](DEMO_GUIDE.md)

[![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?style=flat-square&logo=python&logoColor=white)](https://www.python.org/)
[![Flask](https://img.shields.io/badge/Flask-3.1%2B-292927?style=flat-square&logo=flask&logoColor=white)](https://flask.palletsprojects.com/)
[![React](https://img.shields.io/badge/React-19-477B70?style=flat-square&logo=react&logoColor=white)](https://react.dev/)
[![SQLite](https://img.shields.io/badge/SQLite-Authoritative%20Store-003B57?style=flat-square&logo=sqlite&logoColor=white)](https://www.sqlite.org/)
[![FAISS](https://img.shields.io/badge/FAISS-Semantic%20Index-477B70?style=flat-square)](https://faiss.ai/)
[![Gemini API](https://img.shields.io/badge/Gemini%20API-google--genai-477B70?style=flat-square)](https://ai.google.dev/)

MemoryMesh is a conflict-aware long-term AI memory system that converts incoming information into structured, time-aware memories. It identifies whether new information should be added, update an existing fact, coexist in a different context, or be flagged for review. It preserves source provenance and retrieves evidence appropriate to the user's question and requested time.

![MemoryMesh Memory Chat Workspace](docs/screenshots/memory-chat.png)

---

## Why Conventional AI Memory Fails

Traditional RAG and memory pipelines follow a flat loop:

```text
Store → Retrieve → Generate
```

When facts evolve over time, come from multiple sources, or depend on scope, flat vector retrieval breaks down across six failure modes:

- **Outdated information:** Stale facts stay mixed alongside current facts.
- **Contradictory claims:** Conflicting statements are retrieved together without resolution.
- **Duplicate noise:** Repeated claims inflate relevance and clutter context.
- **Context blindness:** `production` and `staging` environments collide as contradictory values.
- **Uncertain reliability:** Speculative statements are treated as verified truth.
- **Temporal blindness:** Asking what was true *before* an update fails when older records were overwritten.

Consider a simple migration:

- **January:** `"Server A uses Python 3.10."`
- **March:** `"Server A migrated to Python 3.12."`

Blindly appending both chunks lets an LLM answer inconsistently; deleting the older chunk destroys history. A trustworthy memory engine must close `Python 3.10` with a validity end timestamp (`HISTORICAL`) and activate `Python 3.12` (`ACTIVE`), so current queries return `3.12` and historical queries for February accurately return `3.10` with full source attribution.

---

## Our Solution

MemoryMesh treats **SQLite** as the authoritative structured memory store and uses **FAISS** strictly as a supporting semantic index — never as the sole source of truth.

1. **Ingest** natural-language statements or UTF-8 text documents (`.txt`, `.md`, `.csv`, `.log`, `.json`).
2. **Extract** structured claims (entity, attribute, value, context, validity markers, and uncertainty) via Gemini Interactions API (`google-genai`) or the built-in deterministic rule engine.
3. **Resolve** entities, possessives, structural aliases, and canonical attributes (`backend/core/entity_resolver.py`).
4. **Retrieve** candidate memories via structured SQLite lookup plus FAISS semantic similarity.
5. **Analyze & Resolve** each claim against existing memories (`ADD`, `UPDATE`, `COEXIST`, `FLAG`), consolidating duplicate corroborations onto canonical rows without inflating confidence on repeated sources.
6. **Preserve** append-only audit logs, validity intervals (`[valid_from, valid_to)`), typed graph relations, and source quotations.
7. **Retrieve & Validate** query candidates in a strict two-stage pipeline enforcing entity, attribute, context, and temporal eligibility (`backend/core/answer_generator.py`).
8. **Answer or Abstain** strictly from verified records and citations, explicitly abstaining when stored evidence is missing or ambiguous.

---

## Key Capabilities

**Memory intelligence**
- Structured claim extraction with Pydantic JSON schema validation and offline deterministic fallback
- Entity, possessive, and canonical attribute normalization across LLM and rule-based paths
- Duplicate `SAME_FACT` consolidation onto canonical memories without duplicating active rows
- Contradiction detection separating `SAME_FACT`, `UPDATE`, `CONTEXT_DIFFERENCE`, `CONTRADICTION`, `UNCERTAIN`, and `UNRELATED`
- Context-scoped memory operations (`production`, `staging`, `general`) that keep distinct environments separate

**Temporal intelligence**
- Distinct `ACTIVE`, `HISTORICAL`, `UNCERTAIN`, and `DISPUTED` lifecycle states
- Half-open `[valid_from, valid_to)` validity intervals parsed from temporal expressions and observation timestamps
- Non-destructive supersession closing prior facts while retaining full history
- Point-in-time `as_of` retrieval for historical and current-state queries

**Trust and provenance**
- Preserved `sources` records with original text quotes and timestamps
- Per-memory confidence scoring and breakdown tracking
- Independent-source corroboration boosting without same-source confidence inflation
- Strict Stage 2 evidence eligibility checks prior to answer generation
- Explicit abstention (`answerable: false`) when no verified evidence supports the query

**Retrieval and visualization**
- Persistent multi-turn chat sessions stored in SQLite (`chat_conversations`, `chat_messages`)
- Same-conversation entity and pronoun carryover scoped strictly per conversation
- Hybrid SQLite structured filtering plus FAISS (`all-MiniLM-L6-v2` / hash fallback) vector retrieval
- Interactive NetworkX + React Flow Knowledge Graph (`ENTITY`, `MEMORY`, `CONTEXT`, `SOURCE`, `CONFLICT`)
- Searchable Memory Explorer with provenance inspection modal
- Side-by-side Conflict Resolution workflow (`keep_a`, `keep_b`, `coexist`, `dismiss`)
- Chronological per-entity Timeline view

**Application experience**
- Unified single-sidebar workspace (`220px`–`380px` drag/keyboard resizable and collapsible to a `60px` icon rail on desktop)
- Integrated `Your Chats` conversation history with creation, inline rename, deletion, and relative timestamps
- Responsive mobile top-layer `<dialog>` navigation drawer and `Ctrl+K` / `Cmd+K` Command Palette
- Viewport-locked chat workspace with an independently scrollable message stream and bottom-anchored auto-growing composer
- Expandable evidence cards showing supporting memories, intent labels, confidence scores, and quoted sources

---

## Official SNH-AI-03 Requirements Alignment

| Official Requirement | Actual MemoryMesh Implementation |
|---|---|
| **Memory graph** | Live NetworkX `MultiDiGraph` (`backend/storage/graph_store.py`) connecting `ENTITY`, `MEMORY`, `CONTEXT`, `SOURCE`, and `CONFLICT` nodes via typed edges, rendered interactively with React Flow. |
| **Contradiction engine** | Rule + Gemini contradiction analysis (`backend/core/contradiction_detector.py`) driving `ADD`, `UPDATE`, `COEXIST`, and `FLAG` decisions (`backend/core/resolution_engine.py`). |
| **Temporal reasoning** | Non-destructive `[valid_from, valid_to)` interval tracking and historical supersession (`backend/core/temporal_engine.py`). |
| **Provenance tracker** | Immutable `sources` table, quoted excerpts, `memory_operations` logs, and `corroborating_sources` attribution (`backend/services/provenance_service.py`). |
| **Context-aware retrieval** | Hybrid SQLite + FAISS retrieval (`backend/core/memory_retriever.py`) followed by strict entity, attribute, context, and temporal eligibility validation (`backend/core/answer_generator.py`). |
| **Confidence** | Confidence scoring with source/temporal breakdown (`backend/core/confidence_manager.py`) and independent-source corroboration rules (`backend/services/memory_service.py`). |
| **Dependency relationships** | Typed `memory_relations` (`SUPERSEDES`, `CONFLICTS_WITH`, `SUPPORTS`, `RELATED_TO`, `DEPENDS_ON`) persisted in SQLite and projected into the graph. |
| **Demonstration with conflicting information** | Reproducible **Project Atlas** leadership change, corroboration, context separation, and resolution walkthrough in [DEMO_GUIDE.md](DEMO_GUIDE.md). |

---

## System Architecture

```mermaid
flowchart TB
    subgraph Ingestion["Ingestion & Resolution Pipeline"]
        I["Text / Document Input"] --> FE["Fact Extraction\n(Gemini / Rule Engine)"]
        FE --> ER["Entity & Attribute Resolution\n(entity_resolver.py)"]
        ER --> MR["Candidate Memory Retrieval\n(SQLite + FAISS)"]
        MR --> CD["Contradiction Analysis\n(contradiction_detector.py)"]
        CD --> RE["Resolution Engine\n(ADD / UPDATE / COEXIST / FLAG)"]
        RE --> DB[("Authoritative Store\nSQLite")]
        DB --> IDX["NetworkX Graph &\nFAISS Vector Index"]
    end

    subgraph Query["Grounded Query & Chat Pipeline"]
        Q["User Query\n(+ Conversation Carryover)"] --> QU["Query Understanding\n(Intent, Context, as_of)"]
        QU --> CF["Context & Temporal Filtering\n([valid_from, valid_to))"]
        CF --> ERV["Hybrid Evidence Retrieval\n(SQLite + FAISS)"]
        ERV --> VAL["Strict Stage 2 Validation\n(answer_generator.py)"]
        VAL -->|Eligible Evidence| ANS["Grounded Answer +\nMemories & Citations"]
        VAL -->|Missing / Ambiguous| ABS["Explicit Abstention\n(answerable = false)"]
    end
```

---

## Core Memory Operations

- **`ADD`** — Inserts a new active memory when no conflicting or duplicate claim exists for the entity, attribute, and context.
- **`UPDATE`** — Marks an existing `ACTIVE` memory as `HISTORICAL` (closing `valid_to`), inserts the new `ACTIVE` claim, and records a `SUPERSEDES` relation when temporal/migration phrasing establishes a replacement (e.g., `"Server A migrated to Python 3.12 in March 2026"`).
- **`COEXIST`** — Preserves compatible claims side by side across distinct scopes (e.g., `"PostgreSQL"` in `production` coexisting with `"SQLite"` in `staging`), or consolidates `SAME_FACT` corroborations onto the canonical memory with linked corroborating source provenance.
- **`FLAG`** — Preserves both claims, creates an unresolved record in `memory_conflicts`, and sets incompatible facts for review rather than silently guessing or auto-resolving ambiguous contradictions.

---

## Project Atlas Demonstration Scenario

> *Note: **Project Atlas** is synthetic demonstration data initialized locally via `backend.scripts.init_atlas_demo`, not a production customer deployment.*

The walkthrough in [DEMO_GUIDE.md](DEMO_GUIDE.md) demonstrates the full lifecycle end to end:

1. **Seeded Facts & Provenance:** Four baseline claims (`Python`, `PostgreSQL`, `Flask`, lead `Rahul`) backed by `Atlas Kickoff Note`.
2. **Corroboration Consolidation:** Adding `"Rahul leads Project Atlas."` from `Atlas Team Sync` consolidates onto the canonical `Rahul` memory row (`COEXIST`) and attaches corroborating provenance without creating duplicate rows.
3. **Conflicting Leadership Update & Resolution:** Adding `"Priya is the project lead of Project Atlas."` flags a contradiction (`Rahul` vs. `Priya`); resolving in favor of `Priya` transitions `Rahul` to `HISTORICAL` and activates `Priya`.
4. **Historical vs. Current Queries:** `"Who was the original project lead of Project Atlas?"` returns `Rahul` with validity timestamps, while `"Who currently leads Project Atlas?"` returns `Priya`.
5. **Contextual & Sub-Entity Separation:** Production (`PostgreSQL`) and staging (`SQLite`) facts coexist under separate contexts, while team/sub-entity facts remain cleanly scoped.
6. **Abstention on Missing Evidence:** Asking an unstored question (e.g., project budget or unsupported entity) returns confidence `0.00` with zero fabricated facts.

---

## Evaluation and Testing

### Synthetic Benchmark (`evaluate_memory.py`)

Verified on the held-out `test` split (`datasets/generated/test_events.json` and `datasets/evaluation/qa_scenarios.json`, deterministic offline/hash-embedding mode via `python -m backend.scripts.evaluate_memory --split test`):

| Metric | Result | Scope | What It Measures |
|---|---|---|---|
| **Resolution Accuracy** | `1.00` (`59 / 59`) | Held-out `test` events (`ADD`: 9, `UPDATE`: 14, `COEXIST`: 18, `FLAG`: 18) | Proportion of synthetic events mapped to the expected lifecycle action. |
| **Resolution Macro F1** | `1.00` | `ADD`, `UPDATE`, `COEXIST`, `FLAG` | Unweighted F1 mean across all four resolution classes. |
| **Current-State Accuracy** | `1.00` (`9 / 9`) | `current` synthetic QA queries | Correct top retrieved/answered active value for present-tense queries. |
| **Historical-State Accuracy** | `1.00` (`9 / 9`) | `historical` synthetic QA queries | Correct point-in-time historical value retrieval using `valid_from`/`valid_to`. |
| **Retrieval Recall@5** | `1.00` (`18 / 18`) | All `test` QA queries | Share of queries whose expected ground-truth value appears in the top 5 returned memories. |
| **Provenance Coverage** | `1.00` (`27 / 27` facts) | Returned evidence facts (`0.00` missing rate) | Fraction of returned evidence records carrying a valid `source_id` citation. |

*Note: These metrics validate MemoryMesh's resolution, temporal, retrieval, and provenance pipeline on the synthetic evaluation dataset; they are not open-domain production LLM benchmarks.*

### Automated Software Test Suites

Software unit and API integration tests verify code invariants separately from benchmark accuracy:

- **Backend suite (`pytest`):** `111` tests passing across `14` test modules in `backend/tests/` (extraction, entity resolution, duplicate deduplication, temporal intervals, retrieval & carryover validation, provenance, conflict APIs, and chat persistence).
- **Frontend suite (`node frontend/tests/frontend.test.mjs`):** `6` tests passing (API client, graph column layout separation, URL/route state resolution, sidebar bounds/persistence helpers, and relative timestamps), plus `npm --prefix frontend run build` production compilation (`vite build`).

---

## Application Screenshots

Desktop (`1440×900`) captures across all six implemented MemoryMesh views (stored in [`docs/screenshots/`](docs/screenshots/)):

### Memory Chat (`/chat`)
![Memory Chat](docs/screenshots/memory-chat.png)

### Add Memory (`/input`)
![Add Memory](docs/screenshots/add-memory.png)

### Memory Explorer (`/memories`)
![Memory Explorer](docs/screenshots/memory-explorer.png)

### Conflict Resolution (`/conflicts`)
![Conflict Resolution](docs/screenshots/conflict-resolution.png)

### Timeline (`/timeline`)
![Timeline](docs/screenshots/timeline.png)

### Knowledge Graph (`/graph`)
![Knowledge Graph](docs/screenshots/knowledge-graph.png)

---

## Technology Stack

| Layer | Technologies | Role |
|---|---|---|
| **Backend** | Python 3.11+, Flask 3.1+, Flask-CORS, python-dotenv | Application factory, REST blueprints, upload validation, error sanitization |
| **Database and Storage** | SQLite (WAL mode) | Authoritative persistence for entities, sources, memories, relations, operations, conflicts, logs, and chat history |
| **AI and Reasoning** | Gemini API (`google-genai` Interactions API), Pydantic 2 | Structured claim extraction, conflict analysis, query parsing, grounded answer generation, and strict schemas; deterministic fallback when offline |
| **Retrieval and Embeddings** | FAISS (`faiss-cpu`), Sentence Transformers (`all-MiniLM-L6-v2`), NumPy | Semantic candidate retrieval with deterministic hash-embedding fallback |
| **Graph** | NetworkX 3.4+ | In-memory `MultiDiGraph` topology built from SQLite records |
| **Frontend** | React 19, Vite 6, Tailwind CSS 4, `@xyflow/react` (React Flow), `lucide-react` | Responsive single-sidebar SPA, accessible native `<dialog>` modals/drawers, Command Palette, and graph canvas |
| **Testing** | Pytest, Node.js (`node:test`) | Backend unit/integration suites, dataset evaluation scripts, and frontend utility tests |

---

## Setup & Running Locally

### Prerequisites

- **Python 3.11+**
- **Node.js 18+ and npm**

### 1. Clone and Configure Environment

```bash
git clone <your-repo-url>
cd memory-mesh
cp .env.example .env
```

In `.env`:
- Add `GEMINI_API_KEY=<your-key>` for live Gemini reasoning (`GEMINI_MODEL` defaults to `gemini-3.6-flash` in `backend/config.py` / `.env.example`; set any supported model ID).
- Leave `GEMINI_API_KEY=` blank (or set `MEMORYMESH_DISABLE_GEMINI=1`) to run strictly in deterministic offline rule-engine mode.

### 2. Install Dependencies

**Backend:**

```bash
python -m venv .venv
# Windows PowerShell:
.\.venv\Scripts\Activate.ps1
# Linux / macOS:
# source .venv/bin/activate

pip install -r requirements.txt
```

**Frontend:**

```bash
npm --prefix frontend install
```

### 3. Startup Modes (Default DB vs. Isolated Project Atlas Demo DB)

A fresh clone contains **no prebuilt database** (`*.db` and `data/` are excluded from Git). Choose either mode below:

#### Option A — Normal Application Startup (Primary Workspace DB)

Uses `DATABASE_URL` and `FAISS_INDEX_PATH` from `.env` (defaults to `sqlite:///memorymesh.db` and `data/faiss_index`):

```bash
# Terminal 1 — Backend (http://127.0.0.1:5000)
python -m backend.app

# Terminal 2 — Frontend (http://localhost:5173)
npm --prefix frontend run dev
```

#### Option B — Isolated Project Atlas Demo Startup

Seeds a separate demo database (`data/demo_atlas.db` + `data/demo_atlas_faiss/`) without touching `memorymesh.db`:

```bash
# Initialize clean 4-memory Project Atlas database (required on a fresh clone)
python -m backend.scripts.init_atlas_demo --reset
```

Then run using Windows PowerShell helper scripts:

```powershell
# Terminal 1 — Backend (isolated demo DB)
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\start_backend.ps1 -DemoDb

# Terminal 2 — Frontend
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\start_frontend.ps1

# Optional health & baseline count verification
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\check_demo_health.ps1
```

Or on Linux/macOS:

```bash
DATABASE_URL="sqlite:///data/demo_atlas.db" FAISS_INDEX_PATH="data/demo_atlas_faiss" python -m backend.app
```

---

## Testing & Evaluation Commands

```bash
# Backend unit & integration tests
pytest -v

# Frontend utility tests & production build
node frontend/tests/frontend.test.mjs
npm --prefix frontend run build

# Regenerate synthetic dataset & run held-out test evaluation
python -m backend.scripts.generate_dataset
python -m backend.scripts.evaluate_memory --split test

# Focused experiment scripts
python -m experiments.evaluate_conflicts
python -m experiments.evaluate_temporal
python -m experiments.evaluate_retrieval
```

See [datasets/README.md](datasets/README.md) for optional external `LongMemEval` ingestion instructions.

---

## Configuration Reference

| Variable | Default (`.env.example` / `config.py`) | Purpose |
|---|---|---|
| `DATABASE_URL` | `sqlite:///memorymesh.db` | Authoritative SQLite database path |
| `FAISS_INDEX_PATH` | `data/faiss_index` | Local FAISS index directory |
| `GEMINI_API_KEY` | *(empty)* | Gemini API key (empty triggers offline rule engine) |
| `GEMINI_MODEL` | `gemini-3.6-flash` | Gemini model ID passed to `google-genai` |
| `GEMINI_THINKING_LEVEL` | `minimal` | Thinking level configuration |
| `EMBEDDING_MODEL` | `sentence-transformers/all-MiniLM-L6-v2` | Sentence Transformers embedding model |
| `MEMORY_SIMILARITY_THRESHOLD` | `0.72` | Minimum similarity score for semantic candidates |
| `CONFLICT_REVIEW_THRESHOLD` | `0.65` | Conflict flagging review threshold |
| `MAX_RETRIEVED_MEMORIES` | `10` | Maximum retrieved candidate memories per query |
| `MAX_UPLOAD_SIZE_MB` | `5` | Maximum multipart upload size |

---

## REST API Reference

| Endpoint | Description |
|---|---|
| `GET /api/health` | Service status, active database engine, and Gemini/rule-engine status |
| `POST /api/memories` | Ingest JSON text or multipart UTF-8 files (`.txt`, `.md`, `.csv`, `.log`, `.json`) |
| `GET /api/memories` | List memories filtered by `entity`, `entity_id`, `attribute`, `status`, `context`, or `date` |
| `GET /api/memories/<memory_id>` | Retrieve memory record with primary source, corroborating sources, relations, and operation history |
| `GET /api/entities` | List canonical entities |
| `POST /api/entities/<entity_id>/aliases` | Register a non-conflicting alias on an existing entity |
| `GET /api/entities/<entity_id>/history` | Chronological history and attribute timeline for an entity |
| `GET /api/entities/<entity_id>/graph` | Entity-centered NetworkX neighborhood subgraph |
| `GET /api/graph` | Full NetworkX topology across all nodes and relationships |
| `POST /api/query` | Stateless grounded Q&A (`{ question, as_of, context }`) |
| `GET /api/conversations` | List persisted chat conversations |
| `POST /api/conversations` | Create a new chat conversation |
| `GET /api/conversations/<conversation_id>` | Fetch conversation metadata and persisted turns |
| `PATCH /api/conversations/<conversation_id>` | Rename a conversation |
| `DELETE /api/conversations/<conversation_id>` | Delete a conversation and its messages |
| `POST /api/conversations/<conversation_id>/messages` | Ask a grounded question with same-conversation carryover and persist the turn |
| `GET /api/conflicts` | List unresolved (or `status=all`) conflicts with side-by-side claims and sources |
| `POST /api/conflicts/<conflict_id>/resolve` | Resolve a conflict (`keep_a`, `keep_b`, `coexist`, `dismiss`) |
| `GET /api/analytics` | Database memory, conflict, and retrieval statistics |
| `GET /api/operations` | Append-only audit log of memory resolution operations |

---

## Repository Structure

```text
memory-mesh/
├── backend/
│   ├── api/            # Flask blueprints & request validation
│   ├── core/           # Extraction, entity resolution, detector, resolver, temporal, retriever, validation
│   ├── models/         # Pydantic schemas
│   ├── providers/      # Gemini Interactions API provider + offline rule-engine fallback
│   ├── scripts/        # Dataset generator, loader, evaluation runner, demo DB initializer
│   ├── services/       # Ingestion, provenance, retrieval, and evaluation orchestration
│   ├── storage/        # SQLite repository, FAISS vector store, NetworkX graph store
│   ├── tests/          # 14 pytest suites
│   ├── app.py          # Flask application factory
│   └── config.py       # Environment configuration
├── frontend/
│   ├── src/            # React 19 SPA (components, context, 6 pages, services, styles, utils)
│   ├── tests/          # Node.js test suite
│   ├── package.json
│   └── vite.config.js  # Vite dev server & /api proxy configuration
├── datasets/           # Generated synthetic splits (dev/val/test) and QA evaluation scenarios
├── experiments/        # Focused conflict, temporal, and retrieval experiment scripts
├── scripts/            # Windows PowerShell startup and health verification helpers
├── docs/
│   ├── INITIAL_PROJECT_PROPOSAL.md  # Original SNH-AI-03 design proposal (archived for context)
│   └── screenshots/                 # Target directory for genuine UI screenshots
├── .env.example
├── .gitignore
├── DEMO_GUIDE.md
├── README.md
└── requirements.txt
```

---

## Limitations & Scope

- **Deterministic fallback scope:** When `GEMINI_API_KEY` is omitted or offline mode is enabled, extraction and query parsing rely on deterministic regex/keyword rules scoped to common declarative structures rather than open-ended LLM reasoning.
- **Single-workspace local architecture:** Designed as a single-user local Flask + SQLite deployment without authentication, role-based access control, or multi-tenant isolation.
- **Synchronous graph/vector updates:** NetworkX and FAISS indexes are rebuilt/updated locally within the Flask process rather than distributed across background worker queues.
- **Evaluation coverage:** Synthetic splits (`datasets/generated/`) test structured resolution and temporal logic deterministically; live Gemini API latency and external benchmark throughput vary by model tier and quota.

---

## Documentation History

- Live walkthrough & troubleshooting: [DEMO_GUIDE.md](DEMO_GUIDE.md)
- Dataset generation & optional LongMemEval loading: [datasets/README.md](datasets/README.md)
- Archived initial design specification: [docs/INITIAL_PROJECT_PROPOSAL.md](docs/INITIAL_PROJECT_PROPOSAL.md)
