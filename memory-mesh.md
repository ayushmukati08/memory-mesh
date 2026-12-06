# MemoryMesh — Conflict-Aware Long-Term AI Memory

> **Hackathon Track:** Artificial Intelligence  
> **Problem ID:** SNH-AI-03  
> **Project Type:** AI Memory Management / Temporal Reasoning / Knowledge Graph / Intelligent Retrieval  
> **Primary Objective:** Build an intelligent memory engine that stores information over time, detects contradictions, tracks source provenance, handles contextual differences, and retrieves the correct information based on the query and relevant time.

---

# 1. Project Overview

## 1.1 Problem Statement

Conventional AI memory systems commonly follow:

`Store → Retrieve → Generate`

This approach is insufficient for long-term memory.

Information changes over time.

For example:

January:

"Server A uses Python 3.10."

March:

"Server A migrated to Python 3.12."

A basic RAG system may retrieve both statements and generate a confusing answer.

A proper memory system must understand:

- Python 3.10 was historically valid.
- Python 3.12 became valid after migration.
- The old information should not be deleted.
- The latest valid information should be retrieved for current questions.
- Historical questions should still retrieve the old version.
- The source of each statement should be available.

Information may also be contradictory, duplicated, context-dependent, uncertain, or partially reliable.

**MemoryMesh solves this problem by maintaining structured, evolving memories with temporal validity, provenance, confidence, context, contradictions, and relationships.**

## 1.2 Project Goal

Build an intelligent memory management engine capable of:

1. Extracting facts from user-provided information.
2. Identifying entities, attributes and relationships.
3. Searching existing memories.
4. Detecting potential contradictions.
5. Determining whether information should be added, updated, coexist or flagged.
6. Maintaining historical information.
7. Tracking source provenance.
8. Tracking confidence.
9. Retrieving memories using context and time.
10. Providing evidence-backed answers.

The primary focus is the memory engine.

A chat interface is only an interface to the memory engine, not the main innovation.

## 1.3 Target Users

- AI assistants.
- Long-term conversational agents.
- Enterprise knowledge systems.
- Personal knowledge management applications.
- Applications that maintain changing organizational information.

---

# 2. Official Problem Requirements

The implementation must address the official SNH-AI-03 requirements.

| Requirement | Implementation |
|---|---|
| Memory graph | Represent facts, entities and relationships |
| Contradiction engine | Detect conflicts between new and existing information |
| Temporal reasoning | Maintain validity periods and historical facts |
| Provenance tracking | Record source, origin and timestamps |
| Context-aware retrieval | Retrieve information according to context |
| Confidence management | Track reliability of stored information |
| Dependency relationships | Maintain relevant connections between memories |

Official problem statement:

https://snh.hiringspectov.com/tracks/ai/#snh-ai-03

Official rules:

https://snh.hiringspectov.com/rules/

Do not implement only a vector database with an LLM chat interface.

The memory-management operations must be real, structured and testable.

---

# 3. Proposed Solution

Build an intelligent memory management platform.

Working product name: **MemoryMesh**

The application should accept new information, extract facts, compare them with existing memories, decide how to manage them, and retrieve the correct information later.

## 3.1 Example: Information Update

First input:

"Server A uses Python 3.10."

The system stores:

- Entity: Server A
- Attribute: Python version
- Value: 3.10
- Validity: Current at the time of the statement
- Source: User input
- Confidence: Based on source reliability

Later input:

"Server A migrated to Python 3.12 on March 1."

The system must:

1. Identify the same entity.
2. Identify the same attribute.
3. Find the previous memory.
4. Detect a potential update.
5. End the old validity period.
6. Add the new version.
7. Preserve both historical and current information.
8. Maintain source provenance.

Expected memory:

| Version | Validity | Status |
|---|---|---|
| Python 3.10 | Until March 1 | Historical |
| Python 3.12 | From March 1 | Current |

Query:

"What Python version does Server A currently use?"

Expected answer:

"Server A currently uses Python 3.12."

Query:

"What Python version did Server A use in February?"

Expected answer:

"Server A used Python 3.10."

The system must not discard historical information.

## 3.2 Example: Context-Dependent Information

Input 1:

"Rahul works at Google."

Input 2:

"Rahul works at Microsoft."

A naive system might automatically replace the first fact with the second.

That is not reliable.

The system should check:

- Whether the dates differ.
- Whether the person has multiple roles.
- Whether the organization refers to an employer or client.
- Whether the second statement explicitly indicates a job change.
- Whether the sources are reliable.

If both facts can coexist, maintain both with their respective contexts.

If the relationship cannot be established, flag the conflict for clarification.

---

# 4. Core Memory Operations

Implement four primary memory operations.

## 4.1 ADD

Use when no relevant existing fact exists.

Example:

Existing memory: No information about Server A.

New information:

"Server A uses Ubuntu."

Action:

ADD.

## 4.2 UPDATE

Use when new information supersedes an existing fact.

Example:

Existing memory:

"Server A uses Python 3.10."

New information:

"Server A migrated to Python 3.12 on March 1."

Action:

UPDATE.

Preserve the old record and close its validity interval when the update is sufficiently supported.

## 4.3 COEXIST

Use when multiple facts can be true in different contexts.

Example:

"Rahul works at Google as a consultant."

"Rahul works at Microsoft as a full-time employee."

Action:

COEXIST, assuming the contexts and evidence support both.

## 4.4 FLAG

Use when a contradiction cannot be reliably resolved.

Example:

Source A:

"Server A is deployed in Mumbai."

Source B:

"Server A is deployed in Delhi."

If the dates and context do not explain the difference, flag the conflict.

Do not automatically select the newest statement merely because it has a later timestamp.

The system must distinguish between:

- Statement creation time.
- Actual fact validity time.
- Time when the system learned the fact.

These are not necessarily the same.

---

# 5. High-Level Architecture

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

    H --> L[Structured Memory Store]
    I --> L
    J --> L
    K --> L

    L --> M[Memory Graph]
    L --> N[Vector Index]

    O[User Query] --> P[Query Understanding]
    P --> Q[Temporal and Context Filters]
    Q --> R[Memory Retrieval]
    M --> R
    N --> R

    R --> S[Evidence and Provenance]
    S --> T[Answer Generation]
    T --> U[Answer with Sources and History]
```

## 5.1 Architectural Principle

Use structured memory as the source of truth.

The vector database should help find semantically related memories, not replace the structured memory store.

Recommended architecture:

- SQLite: authoritative structured memory storage.
- NetworkX: relationship and dependency graph.
- FAISS: semantic memory retrieval.
- Sentence Transformers: embeddings.
- Gemini: fact extraction and contextual reasoning.

Every stored memory must be traceable to its source.

---

# 6. Core Components

## Component 1: Input Processing

Accept:

- Text statements.
- Multiple statements in one message.
- Conversation history.
- Optional text documents.

Responsibilities:

- Validate input.
- Generate a unique record/request ID.
- Capture source information.
- Capture timestamps.
- Normalize text.
- Send input for fact extraction.

Example input:

"On March 1, our production server migrated from Python 3.10 to Python 3.12."

Do not assume that the current date is the fact's validity date.

Extract the date from the statement where available.

If no validity date is present, distinguish between the observation time and the unknown validity time.

## Component 2: Fact Extraction

Extract structured facts from natural language.

Each fact should include:

- Entity.
- Attribute.
- Value.
- Relationship, where applicable.
- Context.
- Source.
- Observation timestamp.
- Valid-from date, if known.
- Valid-to date, if known.
- Confidence or extraction certainty.

Example:

Input:

"Server A migrated to Python 3.12 on March 1."

Expected extracted representation:

```json
{
  "entity": "Server A",
  "attribute": "python_version",
  "value": "3.12",
  "valid_from": "2026-03-01",
  "valid_to": null,
  "context": "production",
  "source_type": "user_input"
}
```

This is an illustrative example.

The actual extracted values must come from the input.

Use structured LLM output with validation.

Do not trust arbitrary model-generated JSON without checking the schema.

## Component 3: Entity and Attribute Identification

The system must identify whether two facts refer to the same entity and attribute.

Example:

"Server A uses Python 3.10."

"Production machine A runs Python version 3.12."

These might refer to the same entity, but they might not.

Use a combination of:

- Normalized entity names.
- Aliases.
- Context.
- Semantic similarity.
- Explicit identifiers.
- LLM-assisted entity resolution where necessary.

Do not merge entities based solely on embedding similarity.

Store entity aliases and allow entity relationships.

## Component 4: Existing Memory Retrieval

Before inserting a new fact, search the memory store for relevant records.

Use:

1. Exact entity matching.
2. Attribute matching.
3. Context filtering.
4. Semantic similarity.
5. Temporal filtering.

Return a collection of candidate memories.

Example:

```json
{
  "new_fact": {
    "entity": "Server A",
    "attribute": "python_version",
    "value": "3.12"
  },
  "existing_memories": [
    {
      "memory_id": "generated-id",
      "value": "3.10",
      "context": "production",
      "valid_from": "2026-01-01"
    }
  ]
}
```

Never use a hardcoded example as actual memory data.

## Component 5: Contradiction Detection

Determine the relationship between the new fact and existing facts.

Possible relationships:

- SAME_FACT
- UPDATE
- CONTRADICTION
- CONTEXT_DIFFERENCE
- UNRELATED
- UNCERTAIN

Use multiple signals:

- Entity identity.
- Attribute identity.
- Value comparison.
- Negation.
- Context.
- Validity intervals.
- Source reliability.
- Semantic comparison.

Examples:

| Existing fact | New fact | Expected relationship |
|---|---|---|
| Python 3.10 | Python 3.10 | SAME_FACT |
| Python 3.10 | Migrated to 3.12 | UPDATE |
| Works in Delhi | Works in Mumbai | Possible contradiction |
| Consultant at A | Employee at B | Potential COEXIST |
| Server is active | Server is inactive | Potential contradiction |

A contradiction classifier must not assume that all different values are contradictory.

For example:

"Rahul works in Delhi."

"Rahul previously worked in Mumbai."

These can both be true.

## Component 6: Memory Resolution Engine

This is the central component of MemoryMesh.

Input:

- New fact.
- Existing candidate facts.
- Temporal information.
- Context.
- Source reliability.
- Conflict analysis.

Output:

- ADD.
- UPDATE.
- COEXIST.
- FLAG.

The decision must be explainable.

Example:

```json
{
  "action": "UPDATE",
  "reason": "Same entity and attribute, explicit migration statement, and a later validity date.",
  "affected_memory_ids": ["existing-memory-id"],
  "confidence": 0.91
}
```

These values are examples only.

### Important resolution rules

1. Never delete historical facts merely because new information arrives.
2. Never assume the latest observation automatically supersedes older information.
3. Do not merge facts belonging to different contexts.
4. Do not treat uncertainty as certainty.
5. If a contradiction cannot be resolved, FLAG it.
6. Preserve all relevant source references.
7. Maintain a history of memory operations.

Use deterministic rules for clear cases and LLM-assisted reasoning for ambiguous cases.

## Component 7: Temporal Reasoning

Maintain the distinction between:

- `observed_at`: When the system received the information.
- `valid_from`: When the fact became true.
- `valid_to`: When the fact stopped being true.
- `recorded_at`: When the memory was persisted.

Support:

- Current-state queries.
- Historical queries.
- Time-range queries.
- Knowledge-update questions.

Example:

"What was Server A's Python version on February 15?"

The system should query validity intervals, not simply retrieve the latest embedding match.

Use half-open validity intervals where possible:

`[valid_from, valid_to)`

This avoids ambiguity at transition boundaries.

Unknown dates should remain unknown rather than being fabricated.

## Component 8: Provenance Tracker

Every fact must have a source.

Possible sources:

- User input.
- Uploaded document.
- Conversation session.
- Imported dataset.
- External reference, if supported.

Store:

- Source ID.
- Source type.
- Source name.
- Source timestamp.
- Original text or reference.
- Extraction method.
- Source reliability metadata.

The application must allow the user to inspect where a fact originated.

Do not invent source references.

## Component 9: Confidence Management

Confidence should reflect the available evidence.

Possible signals:

- Source reliability.
- Extraction certainty.
- Repeated independent confirmation.
- Contradictory evidence.
- Temporal consistency.
- Entity-matching certainty.

Avoid assigning arbitrary confidence values.

A rule-based confidence calculation is acceptable for the first version, provided its components and limitations are documented.

An LLM's self-reported confidence must not be treated as calibrated probability.

If the evidence is insufficient, mark the fact as uncertain.

## Component 10: Memory Graph

Use NetworkX to maintain entity and memory relationships.

Suggested node types:

- ENTITY
- MEMORY
- SOURCE
- CONFLICT
- CONTEXT

Suggested edges:

- HAS_ATTRIBUTE
- SUPPORTED_BY
- SUPERSEDES
- CONFLICTS_WITH
- RELATED_TO
- VALID_IN_CONTEXT

The graph must be constructed from actual stored data.

Do not generate a decorative graph containing hardcoded nodes.

The graph should update whenever a memory is added, updated, or flagged.

## Component 11: Context-Aware Retrieval

When a user asks a question, identify:

- Entity.
- Requested attribute.
- Time reference.
- Context.
- Whether the user wants current or historical information.

Retrieve matching facts using structured filters and semantic search.

Examples:

"What version does the production server currently use?"

"What version did the development server use in January?"

"When did Server A migrate?"

"What information about Server A is uncertain?"

The system must distinguish current, historical and unresolved information.

## Component 12: Answer Generation

Generate answers using retrieved structured memories.

Each answer should contain:

- Answer.
- Relevant memory IDs.
- Source references.
- Relevant validity dates.
- Conflict warnings, if applicable.
- Uncertainty indicators.

If the system cannot identify a reliable answer, it must say so.

Do not generate unsupported details.

---

# 7. Dataset Strategy

## 7.1 Primary Dataset: LongMemEval

Official repository:

https://github.com/xiaowu0162/LongMemEval

Cleaned Hugging Face dataset:

https://huggingface.co/datasets/xiaowu0162/longmemeval-cleaned

Compatibility rating: **8/10 for long-term memory evaluation; approximately 5/10 for direct contradiction-resolution evaluation.**

LongMemEval contains 500 carefully designed questions covering:

- Information extraction.
- Multi-session reasoning.
- Knowledge updates.
- Temporal reasoning.
- Preferences.
- Abstention.

It is highly relevant to evaluating whether an AI system can maintain and retrieve information over multiple interactions.

However, it is not a complete dataset for every MemoryMesh requirement.

In particular, it does not provide a comprehensive benchmark for:

- Structured contradiction-resolution actions.
- Source reliability scoring.
- Memory graph dependency relationships.
- Full provenance-aware resolution.

Therefore, use it for memory retrieval and temporal evaluation, not as the only dataset.

### Recommended variant

The cleaned dataset provides three useful variants:

| Variant | Approximate size | Recommendation |
|---|---:|---|
| Oracle | 15 MB | Quick smoke testing |
| S Cleaned | 277 MB | Recommended evaluation subset |
| M Cleaned | 2.74 GB | Avoid for this hackathon |

Start with the Oracle variant for initial integration testing.

For a more meaningful evaluation, use 50–100 selected instances from the cleaned S variant.

Do not load the entire M variant.

### Licensing

The cleaned LongMemEval dataset is listed under the MIT license.

Check the upstream repository and dataset card before redistributing raw data.

Keep the original dataset separate from generated project data.

### Evaluation use

Use relevant categories:

- Knowledge update.
- Temporal reasoning.
- Multi-session reasoning.
- Abstention.

Measure answer correctness and retrieval of the supporting memory evidence.

## 7.2 Secondary Dataset: LoCoMo

Repository:

https://github.com/snap-research/locomo

Alternative data mirror:

https://github.com/hudzg/agent-memory/tree/main/locomo

Compatibility rating: **7/10 for long conversational memory; 4/10 for explicit contradiction-resolution labels.**

LoCoMo contains ten long-term conversations with question-answer and event-summarization annotations.

It can help evaluate:

- Long-term information retention.
- Multi-session retrieval.
- Event ordering.
- Conversational fact retrieval.

It is a useful additional dataset but should not become a mandatory dependency.

Check the original dataset license and research-use restrictions before use or redistribution. Do not assume that every mirror has identical licensing terms.

## 7.3 Secondary Dataset: LongMemEval-V2

Repository:

https://github.com/xiaowu0162/LongMemEval-V2/

Hugging Face:

https://huggingface.co/datasets/xiaowu0162/longmemeval-v2

Compatibility rating: **6/10 for the current MemoryMesh prototype.**

This benchmark focuses on long-term memory for agentic environments and includes:

- Static state recall.
- Dynamic state tracking.
- Workflow knowledge.
- Environment-specific failure knowledge.
- Premise awareness.

It is interesting for future expansion, but its trajectory and screenshot-oriented data make it unnecessary for the initial prototype.

Do not spend hackathon time integrating it unless the core memory engine is already complete.

## 7.4 Dataset Selection Decision

Use:

1. LongMemEval cleaned S subset as the primary public evaluation resource.
2. LongMemEval Oracle for quick smoke tests.
3. A small synthetic fact dataset for structured conflict and provenance testing.

LoCoMo and LongMemEval-V2 are optional.

Do not integrate all public datasets.

---

# 8. Custom Dataset Creation

A controlled synthetic dataset is necessary because the available public datasets do not fully cover the required memory-resolution decisions.

However, dataset creation must be automated.

Do not manually write hundreds of records.

## 8.1 Recommended Dataset Size

Generate approximately 300–500 memory events.

Prepare 100–150 manually verified evaluation scenarios.

Suggested distribution:

| Scenario | Approximate records |
|---|---:|
| New information | 60 |
| Updated facts | 80 |
| Direct contradictions | 80 |
| Context-dependent facts | 80 |
| Duplicates | 50 |
| Uncertain information | 50 |
| Total | 400 |

The generator may create multiple events for the same entity.

This is necessary to simulate memory changes over time.

## 8.2 Example Dataset Record

```json
{
  "event_id": "generated-id",
  "entity": "Server-A",
  "attribute": "python_version",
  "value": "3.12",
  "context": "production",
  "observed_at": "2026-03-02T10:00:00Z",
  "valid_from": "2026-03-01",
  "valid_to": null,
  "source_id": "deployment-report-02",
  "source_type": "document",
  "expected_relation": "UPDATE",
  "expected_action": "UPDATE"
}
```

Generate identifiers dynamically.

Do not reuse example IDs.

## 8.3 Scenario Generation Rules

Generate controlled scenarios for:

1. New facts with no previous memory.
2. Exact duplicates.
3. Explicit updates.
4. Explicit negations.
5. Conflicting statements from different sources.
6. Context-dependent information.
7. Historical statements.
8. Unknown validity dates.
9. Multiple simultaneous roles or relationships.
10. Uncertain or unsupported claims.

Every generated test case must have an expected outcome.

## 8.4 Dataset Separation

Maintain:

- Development data.
- Validation data.
- Final evaluation data.

Do not use final evaluation labels to tune the memory resolution rules.

Suggested distribution:

- 70% development.
- 15% validation.
- 15% testing.

Split by scenario/entity groups where possible to reduce leakage.

## 8.5 Dataset Preparation Time

Target:

- Schema definition: 30–45 minutes.
- Generator implementation: 1–2 hours.
- Generation: Minutes.
- Test scenario preparation: 1 hour.
- Manual verification: 1–2 hours.

Estimated total: 4–6 hours.

---

# 9. Technology Stack

Use this stack for the initial implementation.

| Layer | Technology |
|---|---|
| Frontend | React |
| Styling | Tailwind CSS |
| Backend | Python + Flask |
| Database | SQLite |
| Memory graph | NetworkX |
| Embeddings | Sentence Transformers |
| Similarity search | FAISS |
| Fact extraction | Gemini API |
| Semantic reasoning | Gemini API |
| Data processing | Pandas |
| Visualization | React Flow or Cytoscape.js |
| Testing | Pytest |

### Important architectural decisions

1. SQLite is the authoritative store.
2. NetworkX represents memory relationships.
3. FAISS retrieves semantically related memories.
4. Sentence Transformers generates embeddings.
5. Gemini extracts and interprets natural-language facts.
6. Flask coordinates the memory lifecycle.

Do not use multiple databases unnecessarily.

Do not add Neo4j for the initial prototype.

Do not use a vector database as the only memory store.

---

# 10. Proposed Project Structure

```text
memorymesh/
│
├── backend/
│   ├── app.py
│   ├── config.py
│   │
│   ├── api/
│   │   ├── memory_routes.py
│   │   ├── query_routes.py
│   │   ├── graph_routes.py
│   │   └── history_routes.py
│   │
│   ├── core/
│   │   ├── fact_extractor.py
│   │   ├── entity_resolver.py
│   │   ├── memory_retriever.py
│   │   ├── contradiction_detector.py
│   │   ├── resolution_engine.py
│   │   ├── temporal_engine.py
│   │   ├── confidence_manager.py
│   │   └── answer_generator.py
│   │
│   ├── storage/
│   │   ├── database.py
│   │   ├── memory_repository.py
│   │   ├── graph_store.py
│   │   └── vector_store.py
│   │
│   ├── services/
│   │   ├── memory_service.py
│   │   ├── provenance_service.py
│   │   ├── retrieval_service.py
│   │   └── evaluation_service.py
│   │
│   ├── providers/
│   │   ├── base.py
│   │   └── gemini_provider.py
│   │
│   ├── models/
│   │   ├── memory.py
│   │   ├── entity.py
│   │   ├── source.py
│   │   └── conflict.py
│   │
│   ├── tests/
│   │   ├── test_extraction.py
│   │   ├── test_resolution.py
│   │   ├── test_temporal.py
│   │   ├── test_retrieval.py
│   │   └── test_provenance.py
│   │
│   └── scripts/
│       ├── generate_dataset.py
│       ├── load_dataset.py
│       └── evaluate_memory.py
│
├── frontend/
│   ├── src/
│   │   ├── components/
│   │   ├── pages/
│   │   ├── services/
│   │   └── App.jsx
│   └── package.json
│
├── datasets/
│   ├── README.md
│   ├── generated/
│   ├── evaluation/
│   └── .gitkeep
│
├── experiments/
│   ├── evaluate_temporal.py
│   ├── evaluate_conflicts.py
│   └── evaluate_retrieval.py
│
├── .env.example
├── .gitignore
├── requirements.txt
└── README.md
```

The agent can modify this structure if necessary but must preserve the modular separation.

---

# 11. Database Schema

Use SQLite as the authoritative memory store.

## Table 1: entities

| Field | Type |
|---|---|
| id | UUID / TEXT |
| canonical_name | TEXT |
| entity_type | TEXT |
| aliases | JSON |
| created_at | DATETIME |

## Table 2: memories

| Field | Type |
|---|---|
| id | UUID / TEXT |
| entity_id | TEXT |
| attribute | TEXT |
| value | TEXT |
| context | TEXT |
| valid_from | DATETIME / NULL |
| valid_to | DATETIME / NULL |
| observed_at | DATETIME |
| recorded_at | DATETIME |
| confidence_score | REAL |
| status | TEXT |
| source_id | TEXT |

Possible statuses:

- ACTIVE
- HISTORICAL
- UNCERTAIN
- DISPUTED

Do not overwrite the original memory record when it becomes historical.

## Table 3: sources

| Field | Type |
|---|---|
| id | UUID / TEXT |
| source_type | TEXT |
| source_name | TEXT |
| original_content | TEXT |
| source_timestamp | DATETIME |
| reliability_metadata | JSON |

## Table 4: memory_relations

| Field | Type |
|---|---|
| id | UUID / TEXT |
| source_memory_id | TEXT |
| target_memory_id | TEXT |
| relation_type | TEXT |
| created_at | DATETIME |

Possible relation types:

- SUPERSEDES
- CONFLICTS_WITH
- SUPPORTS
- RELATED_TO
- DEPENDS_ON

## Table 5: memory_operations

| Field | Type |
|---|---|
| id | UUID / TEXT |
| new_memory_id | TEXT |
| action | TEXT |
| affected_memory_ids | JSON |
| explanation | TEXT |
| confidence_score | REAL |
| created_at | DATETIME |

## Table 6: memory_conflicts

| Field | Type |
|---|---|
| id | UUID / TEXT |
| memory_a_id | TEXT |
| memory_b_id | TEXT |
| conflict_type | TEXT |
| resolution_status | TEXT |
| explanation | TEXT |
| created_at | DATETIME |

Use foreign keys and appropriate indexes.

Preserve operation history.

Never silently delete or overwrite historical records.

---

# 12. API Design

Implement REST APIs.

## POST /api/memories

Add new information.

Request:

```json
{
  "content": "Server A migrated to Python 3.12 on March 1.",
  "source_type": "user_input"
}
```

Response:

```json
{
  "memory_id": "generated-id",
  "extracted_facts": [],
  "action": "UPDATE",
  "affected_memories": [],
  "explanation": "Generated from actual memory analysis"
}
```

The returned action must be calculated by the resolution engine.

## POST /api/query

Ask questions about stored memory.

Request:

```json
{
  "question": "What Python version does Server A currently use?",
  "as_of": null,
  "context": "production"
}
```

Response:

```json
{
  "answer": "Server A currently uses Python 3.12.",
  "memories_used": [],
  "sources": [],
  "confidence": 0.91,
  "conflicts": []
}
```

## GET /api/memories

List stored memories.

Support filtering by:

- Entity.
- Attribute.
- Status.
- Context.
- Date.

## GET /api/memories/{memory_id}

Return a memory and its provenance.

## GET /api/entities/{entity_id}/history

Return historical facts for an entity.

## GET /api/entities/{entity_id}/graph

Return connected memory nodes and relationships.

## GET /api/conflicts

Return unresolved conflicts.

## POST /api/conflicts/{conflict_id}/resolve

Allow a user to resolve a flagged conflict.

The resolution must be recorded in the operation history.

## GET /api/analytics

Return:

- Total memories.
- Active memories.
- Historical memories.
- Unresolved conflicts.
- Memory updates.
- Retrieval statistics.

---

# 13. Frontend Requirements

The frontend should be simple and functional.

Required pages:

## 13.1 Memory Input

- Text input.
- Optional document upload.
- Submit button.
- Extracted fact preview.
- Resolution action.
- Explanation of the action.

## 13.2 Memory Explorer

Display:

- Entities.
- Stored memories.
- Context.
- Validity dates.
- Source.
- Confidence.
- Memory status.

## 13.3 Conflict Explorer

Show:

- Conflicting memories.
- Source comparison.
- Context differences.
- Temporal information.
- Resolution status.

Allow manual resolution when necessary.

## 13.4 Memory Timeline

Display how a fact evolves.

Example:

```text
January 1
Python 3.10
      |
      v
March 1
Python 3.12
      |
      v
Current
Python 3.12
```

Generate the timeline from database records.

## 13.5 Memory Graph

Use React Flow or Cytoscape.js.

Display:

- Entities.
- Memory nodes.
- Source nodes.
- Relationships.
- Conflict links.

Graph content must be retrieved from the backend.

## 13.6 Memory Chat

Allow users to ask questions about stored information.

Display:

- Generated answer.
- Supporting memories.
- Source references.
- Historical information.
- Uncertainty warnings.

Do not display unsupported answers as verified facts.

---

# 14. Development Workflow

Implement in this exact order.

## Phase 1 — Project Foundation

1. Create repository.
2. Initialize Flask.
3. Initialize React.
4. Set up SQLite.
5. Create database models.
6. Implement health endpoint.
7. Verify frontend/backend communication.

Acceptance criteria:

- Application starts.
- Database initializes.
- Basic API works.

## Phase 2 — Fact Extraction

1. Configure Gemini provider.
2. Implement structured fact extraction.
3. Validate extracted JSON.
4. Normalize entity and attribute fields.
5. Extract timestamps and context.
6. Persist facts.

Acceptance criteria:

- A natural-language statement can be converted into structured memory.
- Invalid extraction results are rejected or retried safely.

## Phase 3 — Memory Retrieval

1. Implement structured entity lookup.
2. Implement attribute matching.
3. Generate embeddings.
4. Create FAISS index.
5. Retrieve similar memories.
6. Combine semantic results with structured filters.

Acceptance criteria:

- New information can find relevant existing memories.
- Similarity does not automatically imply identity.

## Phase 4 — Contradiction and Resolution

1. Implement fact comparison.
2. Implement context comparison.
3. Implement temporal comparison.
4. Implement ADD.
5. Implement UPDATE.
6. Implement COEXIST.
7. Implement FLAG.
8. Persist operation history.

Acceptance criteria:

- All four operations work.
- Historical records are preserved.
- Ambiguous contradictions are flagged.

## Phase 5 — Temporal and Provenance Systems

1. Implement observation timestamps.
2. Implement validity intervals.
3. Implement historical queries.
4. Implement source records.
5. Implement confidence metadata.
6. Implement memory relationships.

Acceptance criteria:

- Current and historical questions return appropriate information.
- Every memory can be traced to its source.

## Phase 6 — Context-Aware Retrieval

1. Parse user questions.
2. Identify requested entity.
3. Identify requested attribute.
4. Identify time reference.
5. Apply context filters.
6. Retrieve supporting memories.
7. Generate answer with references.

Acceptance criteria:

- Current-state queries work.
- Historical queries work.
- Conflicting or uncertain answers are handled honestly.

## Phase 7 — Frontend Integration

1. Build memory input.
2. Build memory explorer.
3. Build conflict explorer.
4. Build timeline.
5. Build memory graph.
6. Build chat interface.
7. Connect APIs.

## Phase 8 — Testing and Finalization

Test:

- New memory.
- Duplicate memory.
- Explicit update.
- Direct contradiction.
- Context-dependent facts.
- Historical retrieval.
- Missing validity dates.
- Missing source.
- Uncertain facts.
- Entity alias matching.
- Multiple sources.
- Manual conflict resolution.
- Database persistence.
- Empty query.
- Invalid model output.

---

# 15. Evaluation Metrics

Measure the memory engine independently of the frontend.

## 15.1 Resolution Accuracy

Compare predicted operations against expected labels.

Metrics:

- ADD precision, recall and F1.
- UPDATE precision, recall and F1.
- COEXIST precision, recall and F1.
- FLAG precision, recall and F1.
- Macro F1.

Macro F1 is useful because some operation classes may occur less frequently than others.

## 15.2 Temporal Evaluation

Measure:

- Current-state retrieval accuracy.
- Historical-state retrieval accuracy.
- Validity-date extraction accuracy.
- Knowledge-update handling accuracy.

## 15.3 Retrieval Evaluation

Measure:

- Recall@K.
- Precision@K, where labels are available.
- Supporting-memory retrieval accuracy.
- Source retrieval accuracy.

## 15.4 Provenance Evaluation

Measure:

- Percentage of returned facts with valid source IDs.
- Correct source attribution.
- Missing provenance rate.

## 15.5 Confidence Evaluation

Measure whether confidence scores correspond to actual correctness.

If there is insufficient calibration data, report confidence as a heuristic score and do not claim calibrated probabilities.

## 15.6 Public Benchmark Evaluation

Use the selected LongMemEval subset for:

- Knowledge updates.
- Temporal reasoning.
- Multi-session reasoning.
- Abstention.

Keep public benchmark results separate from the synthetic conflict-resolution benchmark.

Do not claim that success on synthetic conflict examples proves general real-world contradiction detection.

---

# 16. Strict Development Rules for the AI Coding Agent

These instructions are mandatory.

## Rule 1: No Hardcoding

Never hardcode:

- Memory records.
- Entity IDs.
- Source IDs.
- Resolution decisions.
- Historical dates.
- Confidence scores.
- Graph nodes.
- Analytics.
- Answers.

All memory data must originate from user input, documents, or documented dataset ingestion.

Examples in this README are illustrative only.

## Rule 2: Preserve Historical Information

Never permanently overwrite an existing memory during an update.

Use validity intervals and operation history.

A fact that is no longer current may still be historically correct.

## Rule 3: Do Not Blindly Trust the Latest Information

A newer statement is not automatically correct.

Check:

- Context.
- Entity.
- Attribute.
- Validity period.
- Source.
- Reliability.
- Explicit update language.

If the system cannot resolve a conflict, flag it.

## Rule 4: Structured Store Is the Source of Truth

SQLite must contain authoritative facts.

FAISS is for candidate retrieval.

NetworkX is for relationship representation.

Do not rely on embeddings alone for temporal or logical decisions.

## Rule 5: Real Provenance

Every stored fact must have source metadata.

Never fabricate citations or claim a fact came from a document that was not processed.

## Rule 6: Controlled LLM Usage

Use LLMs for:

- Fact extraction.
- Ambiguous contextual interpretation.
- Natural-language answer generation.

Use deterministic logic for:

- Date comparisons.
- Validity intervals.
- Database updates.
- Record IDs.
- Operation persistence.
- Explicit rule-based cases.

Do not call an LLM for every database operation unnecessarily.

## Rule 7: Entity Resolution Must Be Careful

Do not merge entities merely because their names are similar.

Support aliases and contextual matching.

Ambiguous identity should be flagged rather than silently merged.

## Rule 8: No Fake Frontend Features

The graph must represent actual stored data.

The timeline must represent actual validity records.

The conflict explorer must show real unresolved conflicts.

Do not use static sample nodes to make the project appear functional.

## Rule 9: Security

- Store API credentials in `.env`.
- Provide `.env.example`.
- Validate uploads.
- Restrict file size.
- Sanitize inputs.
- Avoid arbitrary file access.
- Never commit credentials.

## Rule 10: Resource Management

- Use a small public benchmark subset.
- Generate controlled synthetic records.
- Avoid unnecessary model calls.
- Reuse embeddings when the underlying text has not changed.
- Keep vector indexes persistent.
- Avoid loading large datasets into memory unnecessarily.

## Rule 11: Modular Implementation

Separate:

- Extraction.
- Entity matching.
- Retrieval.
- Conflict detection.
- Resolution.
- Temporal reasoning.
- Provenance.
- Answer generation.

Do not put the complete memory lifecycle in one Python file.

## Rule 12: Incremental Development

After each phase:

1. Run the backend.
2. Run tests.
3. Inspect database records.
4. Verify the actual memory operation.
5. Check the API response.
6. Fix failures.
7. Continue only after the phase works.

Do not generate the entire application in one unverified operation.

---

# 17. Environment Configuration

Create `.env.example`:

```env
FLASK_ENV=development
SECRET_KEY=replace_with_random_secret

DATABASE_URL=sqlite:///memorymesh.db

GEMINI_API_KEY=
GEMINI_MODEL=

EMBEDDING_MODEL=sentence-transformers/all-MiniLM-L6-v2

MEMORY_SIMILARITY_THRESHOLD=
CONFLICT_REVIEW_THRESHOLD=
MAX_RETRIEVED_MEMORIES=10
```

Thresholds must be configurable and validated.

Do not blindly assume the example thresholds are correct.

Tune them using the validation dataset.

Use an available supported model ID.

Never place real API credentials in source code.

---

# 18. Final Deliverables

The finished repository must contain:

1. Working React frontend.
2. Working Flask backend.
3. Structured fact extraction.
4. Entity and attribute identification.
5. Structured memory database.
6. Semantic memory retrieval.
7. Contradiction detection.
8. ADD / UPDATE / COEXIST / FLAG operations.
9. Temporal validity management.
10. Historical memory retrieval.
11. Source provenance tracking.
12. Confidence management.
13. Memory graph.
14. Conflict history.
15. Evaluation scripts.
16. Automated tests.
17. Dataset generator.
18. Public dataset ingestion instructions.
19. `.env.example`.
20. Complete installation documentation.

---

# 19. Definition of Done

MemoryMesh is considered complete only when the following scenarios work:

### Scenario A: New information

Input a new fact.

Expected:

- Extract fact.
- Store memory.
- Attach source.
- Return ADD.

### Scenario B: Explicit update

Input an updated version of an existing fact.

Expected:

- Find previous memory.
- Close previous validity interval where justified.
- Add new memory.
- Maintain historical information.
- Return UPDATE.

### Scenario C: Context-dependent information

Input two statements that may both be true in different contexts.

Expected:

- Detect context differences.
- Preserve both facts if supported.
- Return COEXIST.

### Scenario D: Unresolved contradiction

Input two incompatible statements without enough information to resolve them.

Expected:

- Preserve both source records.
- Create a conflict record.
- Mark the conflict unresolved.
- Return FLAG.

### Scenario E: Historical question

Ask what was true at an earlier date.

Expected:

- Retrieve the historically valid fact.
- Return its validity period and source.

### Scenario F: Current question

Ask what is true now.

Expected:

- Retrieve the currently valid fact.
- Avoid returning superseded facts as current.
- Flag unresolved uncertainty.

### Scenario G: Provenance inspection

Inspect any stored memory.

Expected:

- Show the original source.
- Show observation time.
- Show validity information.
- Show the operation history.

---

# 20. Final Implementation Priority

The coding agent must follow this priority order:

| Priority | Feature | Importance |
|---|---|---|
| P0 | Fact extraction | Mandatory |
| P0 | Structured memory storage | Mandatory |
| P0 | Memory retrieval | Mandatory |
| P0 | Contradiction detection | Mandatory |
| P0 | ADD / UPDATE / COEXIST / FLAG | Mandatory |
| P0 | Temporal validity | Mandatory |
| P0 | Source provenance | Mandatory |
| P1 | Confidence management | Important |
| P1 | Context-aware retrieval | Important |
| P1 | Memory graph | Important |
| P1 | Historical timeline | Important |
| P2 | Advanced relationship inference | Optional |
| P2 | Advanced graph analytics | Optional |
| P2 | Multimodal memory | Out of initial scope |

**Final instruction:** Build a reliable, structured, conflict-aware memory engine. The primary evaluation should be based on correct memory operations, temporal accuracy, retrieval correctness, and provenance. Do not waste implementation time on decorative dashboards or complicated graph algorithms before the core memory lifecycle works.
