# MemoryMesh — Conflict-Aware Long-Term AI Memory

**MemoryMesh** (`SNH-AI-03`) is a structured, temporal, provenance-tracked AI memory engine built with Flask, SQLite, NetworkX, FAISS, Sentence Transformers, Gemini API (`google-genai`), and a React + Tailwind CSS + React Flow frontend.

> **Live Demo Runbook:** See [DEMO_GUIDE.md](DEMO_GUIDE.md) for simplified startup scripts, Project Atlas database initialization, the 13-step live demonstration script, fallback procedures, and reset steps.

## Architecture Overview

- **Authoritative Store (`SQLite`)**: Stores `entities`, `sources`, `memories`, `memory_relations`, `memory_operations`, `memory_conflicts`, and `retrieval_logs`. Historical facts are never overwritten or deleted.
- **Fact Extraction & Reasoning (`backend/providers/gemini_provider.py`)**: Uses the `google-genai` Interactions API (`gemini-4-hydrogen`) with strict Pydantic JSON Schema validation when `GEMINI_API_KEY` is configured, and includes a deterministic rule-based engine for offline/test reproducibility.
- **Entity Resolution (`backend/core/entity_resolver.py`)**: Resolves canonical names, structural variants (`Server-A` ↔ `Server A`), and explicit aliases without silently merging ambiguous names (`Production machine A` vs `Server A`).
- **Hybrid Retrieval (`backend/core/memory_retriever.py`, `backend/storage/vector_store.py`)**: Combines structured SQLite entity/attribute/context lookup, FAISS similarity search (`all-MiniLM-L6-v2` with persistent index & hash fallback), and half-open `[valid_from, valid_to)` temporal interval filtering.
- **Contradiction & Resolution Engine (`backend/core/contradiction_detector.py`, `backend/core/resolution_engine.py`)**: Classifies `SAME_FACT`, `UPDATE`, `CONTEXT_DIFFERENCE`, `CONTRADICTION`, `UNCERTAIN`, `UNRELATED` and executes `ADD`, `UPDATE`, `COEXIST`, or `FLAG` with full operation logging.
- **Memory Graph (`backend/storage/graph_store.py`)**: Builds a live NetworkX `MultiDiGraph` from SQLite records (`ENTITY`, `MEMORY`, `SOURCE`, `CONTEXT`, `CONFLICT`).
- **Frontend (`frontend/`)**: Six views — Memory Input (text + document upload), Memory Explorer, Conflict Explorer, Memory Timeline, Memory Graph (React Flow), and Memory Chat.

## Setup & Installation

### 1. Environment Variables

Copy `.env.example` to `.env` and optionally provide your `GEMINI_API_KEY`:

```bash
cp .env.example .env
```

### 2. Backend Setup

```bash
python -m venv .venv
# Windows:
.venv\Scripts\activate
# Linux/macOS:
# source .venv/bin/activate

pip install -r requirements.txt
python -m backend.app
```

Backend runs at `http://127.0.0.1:5000`.

### 3. Frontend Setup

```bash
cd frontend
npm install
npm run dev
```

Frontend runs at `http://localhost:5173` and proxies `/api/*` to `http://127.0.0.1:5000`.

## Running Tests & Benchmarks

```bash
# Run automated pytest suite
pytest -v

# Generate synthetic conflict & temporal dataset (~390 events + 120 QA scenarios)
python -m backend.scripts.generate_dataset

# Run full evaluation on the held-out test split
python -m backend.scripts.evaluate_memory --split test

# Individual experiment scripts
python -m experiments.evaluate_conflicts
python -m experiments.evaluate_temporal
python -m experiments.evaluate_retrieval
```

## REST API Endpoints

- `GET /api/health` — Backend health & LLM configuration status
- `POST /api/memories` — Ingest text JSON or multipart text file upload (`.txt`, `.md`, `.csv`, `.log`, `.json`)
- `GET /api/memories` — List memories with filters (`entity`, `entity_id`, `attribute`, `status`, `context`, `date`)
- `GET /api/memories/<memory_id>` — Full provenance, source, relations, and operation history
- `POST /api/query` — Temporal & context-aware Q&A (`{ question, as_of, context }`)
- `GET /api/entities` — List resolved entities
- `GET /api/entities/<entity_id>/history` — Chronological history & per-attribute timeline
- `GET /api/entities/<entity_id>/graph` — Entity-centered NetworkX subgraph
- `GET /api/graph` — Full NetworkX memory graph
- `GET /api/conflicts` — List unresolved (or all) conflicts with side-by-side provenance
- `POST /api/conflicts/<conflict_id>/resolve` — Manually resolve (`keep_a`, `keep_b`, `coexist`, `dismiss`)
- `GET /api/analytics` — Real-time database counts, operation totals, and retrieval statistics
- `GET /api/operations` — Full audit trail of memory operations
