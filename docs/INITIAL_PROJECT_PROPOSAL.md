> **Document status: Original project proposal.** This document describes the initial project vision and planned approach, not the complete final implementation. The implemented functionality and current architecture are documented in the main [README](../README.md).

# MemoryMesh — Conflict-Aware Long-Term AI Memory (Initial Project Proposal)

**Hackathon Track:** Artificial Intelligence · **Problem ID:** `SNH-AI-03`  
**Project Focus:** AI Memory Management, Temporal Reasoning, Knowledge Graph, and Grounded Retrieval

---

## 1. Project Overview

MemoryMesh is proposed as an intelligent, conflict-aware long-term AI memory engine designed to store evolving information over time, detect contradictions, track source provenance, preserve contextual distinctions, and retrieve accurate evidence based on both the user's question and temporal scope.

The primary technical focus of the project is the **memory management engine** rather than a conversational wrapper. A chat workspace serves only as one interface over structured memory operations, while the underlying engine handles extraction, entity resolution, contradiction analysis, validity tracking, and verifiable provenance.

Intended user groups include:
- AI assistants and long-term conversational agents requiring continuity across sessions.
- Enterprise knowledge systems tracking changing infrastructure, personnel, and policies.
- Personal knowledge management tools and organizational workflows with competing or updated records.

---

## 2. Problem Background

Conventional AI memory pipelines typically follow a flat three-step loop:

```text
Store → Retrieve → Generate
```

While effective for static documents, this paradigm breaks down when real-world facts evolve, conflict, duplicate across sources, or depend on context. Consider a minimal operational timeline:

- **January:** `"Server A uses Python 3.10."`
- **March:** `"Server A migrated to Python 3.12."`

A basic vector-retrieval RAG system may fetch both statements simultaneously and produce an inconsistent answer, or overwrite the earlier entry and lose history altogether. A reliable long-term memory system must understand that:
- `Python 3.10` was historically valid prior to March.
- `Python 3.12` became the active version after migration.
- Superseded information must remain preserved as historical memory rather than being deleted.
- Current queries should return `Python 3.12`, while point-in-time historical queries should still recover `Python 3.10` alongside its source.

---

## 3. Official Problem Statement — SNH-AI-03

MemoryMesh addresses the SpectoV National Hackathon (`SNH-AI-03`) challenge requirements across seven structured dimensions, ensuring memory operations remain explicit and testable rather than relying on an ungrounded vector database:

| Requirement | Proposed Capability |
|---|---|
| **Memory graph** | Structured representation of entities, facts, sources, and typed relationships. |
| **Contradiction engine** | Classification and handling of conflicts between incoming and stored claims. |
| **Temporal reasoning** | Lifecycle state separation with explicit validity periods and historical preservation. |
| **Provenance tracking** | Traceable origin metadata, original statements, and ingestion timestamps. |
| **Context-aware retrieval** | Scoped memory lookup respecting environment, role, and time constraints. |
| **Confidence management** | Evidence-backed reliability tracking avoiding arbitrary or overconfident scores. |
| **Dependency relationships** | Persisted semantic and supersession edges linking related memories. |

---

## 4. Problem Definition

To move beyond naive retrieval, MemoryMesh addresses four underlying semantic and temporal ambiguities:

1. **Temporal Ambiguity (`created` vs. `valid` vs. `observed`):** The system must distinguish among statement creation time, when the fact was actually valid in the world (`valid_from`, `valid_to`), when the system received it (`observed_at`), and when it was written to storage (`recorded_at`). Half-open validity intervals `[valid_from, valid_to)` help eliminate overlap ambiguity at transition dates, while unknown dates should remain explicitly unknown rather than fabricated.
2. **Identity Ambiguity (Entity & Attribute Resolution):** Surface variations such as `"Server A uses Python 3.10"` and `"Production machine A runs Python version 3.12"` may or may not refer to the same machine. Merging entities solely by embedding similarity risks corrupting distinct records.
3. **Contextual Coexistence vs. Contradiction:** Different values for the same entity and attribute are not always conflicting. Statements such as `"Rahul works at Google"` and `"Rahul works at Microsoft"` can legitimately coexist under separate roles or time periods (`consultant` vs. `full-time employee`), whereas `"Server A is deployed in Mumbai"` vs. `"Server A is deployed in Delhi"` without temporal or contextual explanation represents an unresolved contradiction.
4. **Abstention Under Uncertainty:** Newer observations cannot blindly override older records, and unsupported queries must surface uncertainty or abstain rather than fabricating confidence.

---

## 5. Project Objectives

MemoryMesh sets out to achieve ten core functional objectives:

1. Extract structured claims from natural-language statements, multi-sentence inputs, and supported documents.
2. Normalize entities, aliases, attributes, values, contexts, and temporal bounds.
3. Search existing memories using structured filters and semantic similarity before writing new facts.
4. Classify incoming relationships (`SAME_FACT`, `UPDATE`, `CONTRADICTION`, `CONTEXT_DIFFERENCE`, `UNRELATED`, `UNCERTAIN`).
5. Execute explicit, explainable resolution operations (`ADD`, `UPDATE`, `COEXIST`, `FLAG`).
6. Preserve historical facts cleanly without destructive overwrites.
7. Maintain complete source provenance linking every claim to its origin text and timestamp.
8. Compute transparent confidence metadata reflecting source reliability and corroboration.
9. Retrieve memories filtered by entity, context, and point-in-time validity.
10. Generate answers strictly grounded in verified records, sources, and conflict warnings.

### Design Principles
- **Structured store as source of truth:** Relational storage holds authoritative state; vector similarity assists candidate discovery only.
- **Controlled LLM usage:** Reserve LLMs for extraction, ambiguous contextual interpretation, and natural-language synthesis while executing date comparisons, interval logic, ID generation, and persistence deterministically.
- **No fabricated data or fake UI:** All analytics, timelines, conflicts, and graph nodes derive strictly from persisted records.
- **Security & resource hygiene:** Store credentials in environment configuration (`.env`), sanitize and size-limit file uploads, reuse persistent embeddings/indexes, and keep external datasets compact.

---

## 6. Proposed Solution

Under the working name **MemoryMesh**, the proposed platform ingests incoming text or documents, extracts structured claims, retrieves candidate existing memories, evaluates contradiction/context relationships, applies a deterministic resolution action, and updates both an authoritative relational store and supporting graph/vector indexes.

### Illustrative Scenarios

#### Example 1 — Temporal Update (`Server A`)
- **Initial Input:** `"Server A uses Python 3.10."` → Stored as `entity: Server A`, `attribute: python_version`, `value: 3.10`, `status: active`, with source attribution.
- **Later Input:** `"Server A migrated to Python 3.12 on March 1."` → The engine locates the existing `Server A / python_version` memory, recognizes explicit migration language and date, closes `3.10` (`valid_to: March 1`, historical status), and records `3.12` (`valid_from: March 1`, current status):

| Version | Validity Period | State |
|---|---|---|
| `Python 3.10` | Until March 1 | Historical |
| `Python 3.12` | From March 1 onward | Current |

- **Querying:** `"What Python version does Server A currently use?"` returns `Python 3.12`; `"What Python version did Server A use in February?"` returns `Python 3.10`.

#### Example 2 — Context-Dependent Information (`Rahul`)
- **Input 1:** `"Rahul works at Google as a consultant."`
- **Input 2:** `"Rahul works at Microsoft as a full-time employee."`
- Rather than overwriting Input 1, the engine inspects role/context differences, dates, and reliability signals, allowing both facts to `COEXIST` under distinct contexts (`consultant` vs. `full-time employee`), or flagging them via `FLAG` if context cannot reconcile incompatibility.

---

## 7. Core Functional Requirements

The initial architecture divides responsibilities into twelve modular backend components, a relational storage schema, REST APIs, and six frontend inspection views:

### Planned Backend Components
1. **Input Processing:** Accepts raw text, multi-statement notes, conversation context, and UTF-8 documents; assigns request IDs and separates observation time from explicit stated dates.
2. **Fact Extraction:** Converts text into validated Pydantic-checked claims (`entity`, `attribute`, `value`, `context`, `valid_from`, `valid_to`, `uncertainty`), rejecting malformed LLM output safely.
3. **Entity & Attribute Identification:** Combines normalized names, explicit aliases, context cues, and cautious similarity checks without conflating distinct entities (`Server A` vs. `Production machine A`).
4. **Existing Memory Retrieval:** Queries candidate memories through entity matching, attribute matching, context filtering, semantic similarity, and temporal overlap checks.
5. **Contradiction Detection:** Combines entity/attribute identity, value comparison, negation cues, context, validity bounds, and source reliability to assign relationship classes (`SAME_FACT`, `UPDATE`, `CONTRADICTION`, `CONTEXT_DIFFERENCE`, `UNRELATED`, `UNCERTAIN`), recognizing non-conflicting timelines (`"works in Delhi"` vs. `"previously worked in Mumbai"`).
6. **Memory Resolution Engine:** Outputs explainable decisions (`ADD`, `UPDATE`, `COEXIST`, `FLAG`) with human-readable reasons while enforcing historical immutability and context separation.
7. **Temporal Reasoning:** Evaluates current-state, historical point-in-time (`as_of`), time-range, and knowledge-update queries against `[valid_from, valid_to)` intervals.
8. **Provenance Tracker:** Links every fact to a persisted source record (`user_input`, `document`, `conversation`, `imported_dataset`), timestamp, extraction method, and original excerpt.
9. **Confidence Management:** Aggregates transparent evidence signals (source reliability, extraction certainty, independent confirmation, conflicting evidence, temporal consistency) while avoiding uncalibrated LLM self-scores.
10. **Memory Graph:** Maintains a live NetworkX graph of `ENTITY`, `MEMORY`, `SOURCE`, `CONFLICT`, and `CONTEXT` nodes joined by typed relations (`HAS_ATTRIBUTE`, `SUPPORTED_BY`, `SUPERSEDES`, `CONFLICTS_WITH`, `RELATED_TO`, `VALID_IN_CONTEXT`).
11. **Context-Aware Retrieval:** Parses query intent (entity, attribute, time reference, context, current vs. historical vs. uncertain scope) and filters retrieved evidence accordingly.
12. **Grounded Answer Generation:** Synthesizes answers citing supporting memory IDs, sources, validity intervals, and conflict/uncertainty warnings — abstaining cleanly when evidence is insufficient.

### Planned Storage Schema (SQLite)
- `entities`: `id`, `canonical_name`, `entity_type`, `aliases` (JSON), `created_at`
- `memories`: `id`, `entity_id`, `attribute`, `value`, `context`, `valid_from`, `valid_to`, `observed_at`, `recorded_at`, `confidence_score`, `status` (`ACTIVE`, `HISTORICAL`, `UNCERTAIN`, `DISPUTED`), `source_id`
- `sources`: `id`, `source_type`, `source_name`, `original_content`, `source_timestamp`, `reliability_metadata` (JSON)
- `memory_relations`: `id`, `source_memory_id`, `target_memory_id`, `relation_type` (`SUPERSEDES`, `CONFLICTS_WITH`, `SUPPORTS`, `RELATED_TO`, `DEPENDS_ON`), `created_at`
- `memory_operations`: `id`, `new_memory_id`, `action`, `affected_memory_ids` (JSON), `explanation`, `confidence_score`, `created_at`
- `memory_conflicts`: `id`, `memory_a_id`, `memory_b_id`, `conflict_type`, `resolution_status`, `explanation`, `created_at`

### Planned REST Endpoints & Frontend Views
- **REST APIs:** `POST /api/memories`, `POST /api/query`, `GET /api/memories`, `GET /api/memories/{memory_id}`, `GET /api/entities/{entity_id}/history`, `GET /api/entities/{entity_id}/graph`, `GET /api/conflicts`, `POST /api/conflicts/{conflict_id}/resolve`, and `GET /api/analytics`.
- **Frontend Pages:** **Memory Input** (text/document ingestion + resolution preview), **Memory Explorer** (searchable table with contexts, dates, confidence, and sources), **Conflict Explorer** (side-by-side comparison and manual resolution), **Memory Timeline** (chronological attribute evolution), **Memory Graph** (React Flow / Cytoscape.js interactive network), and **Memory Chat** (grounded answers with supporting evidence, history, and uncertainty warnings).

---

## 8. Proposed Memory Operations

| Operation | Trigger Condition | Example & Handling |
|---|---|---|
| **`ADD`** | No relevant memory exists for the entity, attribute, and context. | `"Server A uses Ubuntu"` with no prior OS memory → inserts a new `ACTIVE` record linked to its source. |
| **`UPDATE`** | New claim explicitly supersedes an existing fact with temporal or migration evidence. | `"Server A migrated to Python 3.12 on March 1"` → closes `Python 3.10` (`HISTORICAL`, `valid_to = March 1`) and stores `Python 3.12` (`ACTIVE`). |
| **`COEXIST`** | Multiple statements are compatible across distinct contexts or reinforce existing knowledge. | `"Rahul works at Google as a consultant"` and `"Rahul works at Microsoft as a full-time employee"` → retains both facts in their respective contexts. |
| **`FLAG`** | Claims are incompatible and context/timestamps do not conclusively resolve which holds. | Source A: `"Server A is deployed in Mumbai"` vs. Source B: `"Server A is deployed in Delhi"` → preserves both, records an unresolved conflict, and awaits manual resolution. |

---

## 9. Proposed System Architecture

```mermaid
flowchart TD
    A[User Input / Document] --> B[Input Processing]
    B --> C[Fact Extraction]
    C --> D[Entity and Attribute Identification]
    D --> E[Existing Memory Search]
    E --> F[Context and Contradiction Analysis]
    F --> G[Memory Resolution Engine]

    G --> H[ADD]
    G --> I[UPDATE]
    G --> J[COEXIST]
    G --> K[FLAG]

    H --> L[Structured Memory Store - SQLite]
    I --> L
    J --> L
    K --> L

    L --> M[Memory Graph - NetworkX]
    L --> N[Vector Index - FAISS]

    O[User Query] --> P[Query Understanding]
    P --> Q[Temporal and Context Filters]
    Q --> R[Memory Retrieval]
    M --> R
    N --> R

    R --> S[Evidence and Provenance Validation]
    S --> T[Answer Generation]
    T --> U[Grounded Answer with Sources and History]
```

**Core Architectural Principle:** SQLite acts as the single authoritative store for facts, validity intervals, and audit history. FAISS accelerates semantic candidate retrieval, NetworkX captures structural relationships, and Gemini handles structured natural-language extraction and ambiguous reasoning.

---

## 10. Technology Selection and Rationale

| Layer | Planned Technology | Rationale |
|---|---|---|
| **Frontend UI** | React + Tailwind CSS | Modular component architecture and rapid responsive styling |
| **Graph Visualization** | React Flow or Cytoscape.js | Interactive node/edge inspection backed directly by backend graph JSON |
| **Backend API** | Python + Flask | Lightweight REST orchestration and clean integration with Python ML/NLP tooling |
| **Authoritative Store** | SQLite | Zero-ops relational ACID persistence with foreign keys and indexes without multi-DB sprawl |
| **Memory Graph** | NetworkX | In-process graph construction without external graph infrastructure (avoiding Neo4j overhead in the prototype) |
| **Embeddings & Search** | Sentence Transformers + FAISS | Fast local semantic vector retrieval paired with persistent index files |
| **Extraction & Reasoning** | Gemini API + Pydantic | Schema-constrained structured outputs paired with deterministic rule logic |
| **Data & Testing** | Pandas + Pytest | Reproducible synthetic dataset generation and automated lifecycle testing |

---

## 11. Dataset Strategy

Because public long-term memory datasets test temporal recall and multi-session chat well but lack fine-grained conflict-resolution labels (`ADD`/`UPDATE`/`COEXIST`/`FLAG`) and source reliability signals, a hybrid dataset strategy was planned:

### 11.1 Public Evaluation Benchmarks
1. **LongMemEval (Primary External Benchmark):** 500 questions spanning extraction, multi-session reasoning, knowledge updates, temporal reasoning, preferences, and abstention (~8/10 long-term memory fit; ~5/10 explicit contradiction fit). Planned strategy selects **LongMemEval Oracle (~15 MB)** for smoke tests and a 50–100 sample subset of **S Cleaned (~277 MB)** (avoiding **M Cleaned (2.74 GB)** for prototype bounds), respecting MIT licensing terms.
2. **LoCoMo (Optional Secondary):** Ten multi-session conversations with QA and event-summarization annotations (~7/10 retention fit; ~4/10 conflict label fit), used optionally subject to upstream license verification.
3. **LongMemEval-V2 (Future Scope):** Agentic environment state/workflow memory (~6/10 initial prototype fit), deferred beyond core prototype milestones.

### 11.2 Automated Synthetic Conflict & Temporal Dataset
To benchmark contradiction detection and resolution deterministically without writing hundreds of records by hand, an automated dataset generator targets **300–500 sequential memory events (~400 balanced across new facts [60], updates [80], direct contradictions [80], context-dependent facts [80], duplicates [50], and uncertain claims [50])** alongside **100–150 verified evaluation QA scenarios**.

Data is partitioned by entity/scenario group into **70% development**, **15% validation** (threshold tuning), and **15% held-out test** splits to prevent entity leakage across splits (estimated 4–6 hours dataset preparation budget).

---

## 12. Evaluation Strategy

Evaluation measures the memory engine independently of the frontend across six dimensions:

- **Resolution Accuracy:** Per-class Precision, Recall, F1 (`ADD`, `UPDATE`, `COEXIST`, `FLAG`), and unweighted **Macro F1** (essential for imbalanced resolution classes).
- **Temporal Evaluation:** Current-state retrieval accuracy, historical-state retrieval accuracy, validity-date extraction accuracy, and knowledge-update handling.
- **Retrieval Evaluation:** `Recall@K`, `Precision@K` (where labeled), supporting-memory selection, and source retrieval accuracy.
- **Provenance Evaluation:** Valid `source_id` presence rate, source attribution accuracy, and missing-provenance rate.
- **Confidence Management:** Checking alignment between heuristic confidence scores and empirical correctness without claiming calibrated statistical probability prematurely.
- **Public Benchmark Separation:** Reporting external LongMemEval results separately from synthetic conflict benchmarks, avoiding overclaiming synthetic accuracy as general real-world performance.

---

## 13. Development Roadmap

Implementation follows an eight-phase incremental workflow where each phase undergoes database, API, and behavioral verification before advancing:

1. **Phase 1 — Project Foundation:** Repository structure, Flask app factory, React frontend scaffold, SQLite schema, core models, and `/api/health`.
2. **Phase 2 — Fact Extraction:** Gemini provider setup, Pydantic schema validation, entity/attribute normalization, and date/context extraction.
3. **Phase 3 — Memory Retrieval:** Structured entity/attribute lookup, embeddings, persistent FAISS index, and hybrid ranking.
4. **Phase 4 — Contradiction & Resolution:** Fact/context/temporal comparison, `ADD`/`UPDATE`/`COEXIST`/`FLAG` execution, and append-only operation logging.
5. **Phase 5 — Temporal & Provenance Systems:** Observation vs. validity intervals, historical point-in-time queries, source records, confidence metadata, and typed memory relations.
6. **Phase 6 — Context-Aware Retrieval:** Intent parsing (entity, attribute, time, context), filtered evidence selection, and citation-backed answering/abstention.
7. **Phase 7 — Frontend Integration:** Memory Input, Explorer, Conflict Explorer, Timeline, Memory Graph, and Memory Chat views connected to REST APIs.
8. **Phase 8 — Testing & Finalization:** Automated unit/integration coverage across duplicates, updates, contradictions, missing dates, aliases, multi-source claims, manual conflict resolution, empty/invalid inputs, and benchmark evaluation.

### Priority Tiering
- **P0 (Mandatory Core):** Extraction, structured SQLite storage, retrieval, contradiction detection, `ADD`/`UPDATE`/`COEXIST`/`FLAG`, temporal validity, and source provenance.
- **P1 (Important):** Confidence management, context-aware retrieval, NetworkX memory graph, and chronological timeline.
- **P2 (Optional / Future):** Advanced relationship inference, graph analytics; multimodal memory explicitly out of initial scope.

---

## 14. Expected Outcomes

The initial proposal defines completion against seven core validation scenarios plus full repository deliverables:

- **Scenario A (New Fact):** Extracts claim, attaches source, stores memory, returns `ADD`.
- **Scenario B (Explicit Update):** Closes previous validity period (`HISTORICAL`), stores new version (`ACTIVE`), preserves both, returns `UPDATE`.
- **Scenario C (Contextual Difference):** Preserves compatible multi-context claims cleanly (`COEXIST`).
- **Scenario D (Unresolved Contradiction):** Preserves both competing records, creates unresolved conflict entry, returns `FLAG`.
- **Scenario E (Historical Query):** Returns the historically valid fact with validity bounds and source.
- **Scenario F (Current Query):** Returns currently active truth while excluding superseded facts and warning on unresolved conflicts.
- **Scenario G (Provenance Inspection):** Surfaces original source content, observation timestamp, validity interval, and operation history.

Planned repository deliverables span the working Flask backend, React frontend, evaluation/dataset scripts, pytest suite, `.env.example`, and setup/dataset documentation.

---

## 15. References

- **SpectoV National Hackathon — AI Track (`SNH-AI-03`):** https://snh.hiringspectov.com/tracks/ai/#snh-ai-03
- **SpectoV Official Rules:** https://snh.hiringspectov.com/rules/
- **LongMemEval Repository & Dataset:** https://github.com/xiaowu0162/LongMemEval · https://huggingface.co/datasets/xiaowu0162/longmemeval-cleaned
- **LoCoMo Repository & Mirror:** https://github.com/snap-research/locomo · https://github.com/hudzg/agent-memory/tree/main/locomo
- **LongMemEval-V2 Repository & Dataset:** https://github.com/xiaowu0162/LongMemEval-V2/ · https://huggingface.co/datasets/xiaowu0162/longmemeval-v2
