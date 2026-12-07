"""Orchestrates memory ingestion, conflict resolution, and manual conflict triage."""

from __future__ import annotations

import logging
import re
import threading
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from backend.core.confidence_manager import ConfidenceManager
from backend.core.contradiction_detector import ContradictionDetector
from backend.core.entity_resolver import EntityResolver
from backend.core.fact_extractor import FactExtractor
from backend.core.memory_retriever import MemoryRetriever
from backend.core.resolution_engine import ResolutionEngine
from backend.core.temporal_engine import TemporalEngine
from backend.models.conflict import ConflictResolutionRequest, ConflictStatus
from backend.models.memory import (
    ConflictRelation,
    ExtractedFact,
    MemoryRecord,
    MemoryStatus,
    RelationType,
    ResolutionAction,
)
from backend.models.source import SourceRecord
from backend.storage.graph_store import GraphStore
from backend.storage.memory_repository import MemoryRepository
from backend.storage.vector_store import VectorStore

logger = logging.getLogger(__name__)


class MemoryService:
    """Coordinates the full write-path memory lifecycle."""

    def __init__(
        self,
        repo: MemoryRepository,
        fact_extractor: FactExtractor,
        entity_resolver: EntityResolver,
        retriever: MemoryRetriever,
        contradiction_detector: ContradictionDetector,
        resolution_engine: ResolutionEngine,
        vector_store: VectorStore,
        graph_store: GraphStore,
        conflict_review_threshold: float = 0.65,
    ) -> None:
        self.repo = repo
        self.fact_extractor = fact_extractor
        self.entity_resolver = entity_resolver
        self.retriever = retriever
        self.contradiction_detector = contradiction_detector
        self.resolution_engine = resolution_engine
        self.vector_store = vector_store
        self.graph_store = graph_store
        self.conflict_review_threshold = conflict_review_threshold
        self._batch_state = threading.local()

    def reconcile_indexes(self) -> None:
        """Rebuild vector and graph indexes strictly from committed SQLite records."""
        memories = self.repo.list_memories(limit=100000)
        memory_texts: List[Tuple[str, str]] = [
            (
                mem.id,
                f"{mem.entity_name or mem.entity_id} {mem.attribute} {mem.value} {mem.context}".strip(),
            )
            for mem in memories
        ]
        self.vector_store.rebuild(memory_texts)
        self.graph_store.rebuild()

    def _safe_reconcile_indexes(self) -> None:
        """Best-effort index reconciliation after a failed write without masking the original error."""
        try:
            self.reconcile_indexes()
        except Exception as exc:
            logger.warning("Index reconciliation after failed write failed: %s", exc)

    def ingest_text(
        self,
        content: str,
        source_type: str = "user_input",
        source_name: str = "Direct Input",
        observed_at: Optional[str] = None,
        reliability_metadata: Optional[Dict[str, Any]] = None,
        reference_date: Optional[str] = None,
        source_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        if not content or not content.strip():
            raise ValueError("Input content must not be empty.")

        obs_ts = observed_at or datetime.now(timezone.utc).isoformat()
        extraction = self.fact_extractor.extract(
            content.strip(),
            reference_date=reference_date or obs_ts,
        )
        if not extraction.facts:
            raise ValueError("No structured facts could be extracted from the input.")

        results: List[Dict[str, Any]] = []
        pending_vectors: List[Tuple[str, str]] = []
        self._batch_state.pending_vectors = pending_vectors
        self._batch_state.needs_vector_rebuild = False
        try:
            with self.repo.db.transaction():
                source = self.repo.create_source(
                    source_type=source_type,
                    source_name=source_name,
                    original_content=content.strip(),
                    source_timestamp=obs_ts,
                    reliability_metadata=reliability_metadata or {},
                    source_id=source_id,
                )

                for fact in extraction.facts:
                    res = self._process_single_fact(
                        fact=fact,
                        source=source,
                        observed_at=obs_ts,
                    )
                    results.append(res)

                if getattr(self._batch_state, "needs_vector_rebuild", False):
                    self.reconcile_indexes()
                else:
                    for mem_id, embed_text in pending_vectors:
                        self.vector_store.add_memory(mem_id, embed_text)
                    self.graph_store.rebuild()
        except Exception:
            self._safe_reconcile_indexes()
            raise
        finally:
            self._batch_state.pending_vectors = None
            self._batch_state.needs_vector_rebuild = False

        primary = results[0]
        return {
            "memory_id": primary["memory_id"],
            "memory_ids": [r["memory_id"] for r in results],
            "entity_id": primary["entity_id"],
            "entity_name": primary["entity_name"],
            "source_id": source.id,
            "extraction_method": extraction.extraction_method,
            "extracted_facts": [f.model_dump() for f in extraction.facts],
            "action": primary["action"],
            "affected_memories": primary["affected_memories"],
            "explanation": primary["explanation"],
            "confidence": primary["confidence"],
            "results": results,
        }

    def ingest_structured_fact(
        self,
        fact: ExtractedFact,
        source_type: str = "imported_dataset",
        source_name: str = "Dataset Record",
        original_content: Optional[str] = None,
        observed_at: Optional[str] = None,
        reliability_metadata: Optional[Dict[str, Any]] = None,
        source_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        obs_ts = observed_at or datetime.now(timezone.utc).isoformat()
        content = original_content or fact.raw_clause or f"{fact.entity} {fact.attribute} {fact.value}"
        try:
            with self.repo.db.transaction():
                source = self.repo.create_source(
                    source_type=source_type,
                    source_name=source_name,
                    original_content=content,
                    source_timestamp=obs_ts,
                    reliability_metadata=reliability_metadata or {},
                    source_id=source_id,
                )
                return self._process_single_fact(fact=fact, source=source, observed_at=obs_ts)
        except Exception:
            self._safe_reconcile_indexes()
            raise

    def _is_independent_source(self, target_mem: MemoryRecord, new_source: SourceRecord) -> bool:
        """Return True only when new_source is genuinely distinct from existing provenance on target_mem."""
        known_source_ids = [target_mem.source_id]
        for op in self.repo.list_operations(memory_id=target_mem.id):
            for sid in re.findall(r"\[source_id:([^\]]+)\]", op.explanation or ""):
                sid_clean = sid.strip()
                if sid_clean and sid_clean not in known_source_ids:
                    known_source_ids.append(sid_clean)

        new_type = new_source.source_type.strip().lower()
        new_name = new_source.source_name.strip().lower()

        for sid in known_source_ids:
            if sid == new_source.id:
                return False
            existing_src = self.repo.get_source(sid)
            if existing_src is None:
                continue
            old_type = existing_src.source_type.strip().lower()
            old_name = existing_src.source_name.strip().lower()
            if old_type == new_type and old_name == new_name:
                return False

        return True

    def _select_canonical_match(self, memory_ids: List[str], incoming_context: str) -> Optional[MemoryRecord]:
        matches = [self.repo.get_memory(mid) for mid in memory_ids]
        valid = [m for m in matches if m is not None]
        if not valid:
            return None
        ctx_low = incoming_context.strip().lower()
        for m in valid:
            if m.context.strip().lower() == ctx_low:
                return m
        for m in valid:
            if m.status == MemoryStatus.ACTIVE:
                return m
        return valid[0]

    def _process_single_fact(
        self,
        fact: ExtractedFact,
        source: SourceRecord,
        observed_at: str,
    ) -> Dict[str, Any]:
        ent_res = self.entity_resolver.resolve_or_create(
            mention=fact.entity,
            entity_type=fact.entity_type,
        )
        entity = ent_res.entity

        candidates = self.retriever.retrieve_for_ingestion(
            entity_id=entity.id,
            attribute=fact.attribute,
            value=fact.value,
            context=fact.context,
        )
        candidate_memories = [c.memory for c in candidates]

        comparisons = self.contradiction_detector.compare_with_candidates(
            new_fact=fact,
            candidates=candidate_memories,
            new_source=source,
        )

        independent_same = [
            c
            for c in comparisons
            if c.relation == ConflictRelation.SAME_FACT
            and c.existing_memory is not None
            and self._is_independent_source(c.existing_memory, source)
        ]
        has_conflict = any(
            c.relation in (ConflictRelation.CONTRADICTION, ConflictRelation.UNCERTAIN)
            for c in comparisons
        )

        confidence, breakdown = ConfidenceManager.score_fact(
            fact=fact,
            source=source,
            entity_match_confidence=ent_res.match_confidence,
            confirmations=len(independent_same),
            has_conflict=has_conflict,
        )

        decision = self.resolution_engine.resolve(
            new_fact=fact,
            comparisons=comparisons,
            confidence_score=confidence,
            new_source=source,
            conflict_review_threshold=self.conflict_review_threshold,
        )

        # Duplicate corroboration: consolidate onto canonical existing memory without inserting a duplicate row
        if (
            decision.action == ResolutionAction.COEXIST
            and decision.relation_detected == ConflictRelation.SAME_FACT
            and decision.details.get("is_duplicate_corroboration")
            and decision.affected_memory_ids
        ):
            target_mem = self._select_canonical_match(decision.affected_memory_ids, fact.context)
            if target_mem is not None:
                independent = self._is_independent_source(target_mem, source)
                refined_context = (
                    fact.context
                    if target_mem.context.strip().lower() == "general"
                    and fact.context.strip().lower() != "general"
                    else None
                )
                updated_confidence = (
                    round(min(0.99, target_mem.confidence_score + 0.04), 3)
                    if independent
                    else target_mem.confidence_score
                )
                updated_mem = (
                    self.repo.transition_memory_state(
                        memory_id=target_mem.id,
                        confidence_score=updated_confidence if independent else None,
                        context=refined_context,
                    )
                    or target_mem
                )

                note_parts = [
                    decision.reason,
                    f"Source '{source.source_name}' ({source.source_type}) [source_id:{source.id}].",
                ]
                if refined_context:
                    note_parts.append(f"Refined context from 'general' to '{refined_context}'.")
                if not independent:
                    note_parts.append("Repeated source; confidence unchanged.")
                op_explanation = " ".join(note_parts)

                self.repo.create_operation(
                    new_memory_id=updated_mem.id,
                    action=ResolutionAction.COEXIST,
                    affected_memory_ids=[updated_mem.id],
                    explanation=op_explanation,
                    confidence_score=updated_mem.confidence_score,
                )

                pending_vectors = getattr(self._batch_state, "pending_vectors", None)
                if pending_vectors is not None:
                    if refined_context:
                        self._batch_state.needs_vector_rebuild = True
                else:
                    if refined_context:
                        self.reconcile_indexes()
                    else:
                        self.graph_store.rebuild()

                return {
                    "memory_id": updated_mem.id,
                    "entity_id": entity.id,
                    "entity_name": entity.canonical_name,
                    "ambiguous_entity_candidates": ent_res.ambiguous_candidates,
                    "extracted_fact": fact.model_dump(),
                    "action": decision.action.value,
                    "affected_memories": [updated_mem.model_dump()],
                    "explanation": op_explanation,
                    "confidence": updated_mem.confidence_score,
                    "confidence_breakdown": updated_mem.confidence_breakdown or breakdown,
                    "status": updated_mem.status.value,
                    "corroborated_existing": True,
                }

        # Persist new memory (never overwrite existing memory rows)
        new_memory = self.repo.create_memory(
            entity_id=entity.id,
            attribute=fact.attribute,
            value=fact.value,
            source_id=source.id,
            context=fact.context,
            valid_from=TemporalEngine.normalize_date_str(fact.valid_from) if fact.valid_from else None,
            valid_to=TemporalEngine.normalize_date_str(fact.valid_to) if fact.valid_to else None,
            observed_at=observed_at,
            confidence_score=decision.confidence,
            status=decision.mark_new_as_status,
            confidence_breakdown=breakdown,
        )

        # Apply resolution side-effects
        if decision.action == ResolutionAction.UPDATE:
            close_ts = decision.close_previous_valid_to or observed_at
            for old_id in decision.affected_memory_ids:
                self.repo.transition_memory_state(
                    memory_id=old_id,
                    status=MemoryStatus.HISTORICAL,
                    valid_to=close_ts,
                )
                self.repo.create_relation(
                    source_memory_id=new_memory.id,
                    target_memory_id=old_id,
                    relation_type=RelationType.SUPERSEDES,
                )

        elif decision.action == ResolutionAction.COEXIST:
            rel_type = (
                RelationType.SUPPORTS
                if decision.relation_detected == ConflictRelation.SAME_FACT
                else RelationType.RELATED_TO
            )
            for other_id in decision.affected_memory_ids:
                self.repo.create_relation(
                    source_memory_id=new_memory.id,
                    target_memory_id=other_id,
                    relation_type=rel_type,
                )
                if decision.relation_detected == ConflictRelation.SAME_FACT:
                    existing_mem = self.repo.get_memory(other_id)
                    if existing_mem:
                        boosted = min(0.99, existing_mem.confidence_score + 0.04)
                        self.repo.transition_memory_state(
                            memory_id=other_id,
                            confidence_score=boosted,
                        )

        elif decision.action == ResolutionAction.FLAG:
            conflict_type = decision.details.get("conflict_type", "VALUE_CONTRADICTION")
            for other_id in decision.affected_memory_ids:
                if conflict_type == "VALUE_CONTRADICTION":
                    self.repo.transition_memory_state(
                        memory_id=other_id,
                        status=MemoryStatus.DISPUTED,
                    )
                self.repo.create_relation(
                    source_memory_id=new_memory.id,
                    target_memory_id=other_id,
                    relation_type=RelationType.CONFLICTS_WITH,
                )
                self.repo.create_conflict(
                    memory_a_id=other_id,
                    memory_b_id=new_memory.id,
                    conflict_type=conflict_type,
                    explanation=decision.reason,
                    resolution_status=ConflictStatus.UNRESOLVED,
                )

        # Persist operation history
        self.repo.create_operation(
            new_memory_id=new_memory.id,
            action=decision.action,
            affected_memory_ids=decision.affected_memory_ids,
            explanation=decision.reason,
            confidence_score=decision.confidence,
        )

        # Index in FAISS & update graph (batched across multi-fact ingest_text)
        embed_text = f"{entity.canonical_name} {fact.attribute} {fact.value} {fact.context}"
        pending_vectors = getattr(self._batch_state, "pending_vectors", None)
        if pending_vectors is not None:
            pending_vectors.append((new_memory.id, embed_text))
        else:
            self.vector_store.add_memory(new_memory.id, embed_text)
            self.graph_store.rebuild()

        affected_dicts: List[Dict[str, Any]] = []
        for aid in decision.affected_memory_ids:
            m = self.repo.get_memory(aid)
            if m:
                affected_dicts.append(m.model_dump())

        return {
            "memory_id": new_memory.id,
            "entity_id": entity.id,
            "entity_name": entity.canonical_name,
            "ambiguous_entity_candidates": ent_res.ambiguous_candidates,
            "extracted_fact": fact.model_dump(),
            "action": decision.action.value,
            "affected_memories": affected_dicts,
            "explanation": decision.reason,
            "confidence": decision.confidence,
            "confidence_breakdown": breakdown,
            "status": new_memory.status.value,
        }

    def resolve_conflict(self, conflict_id: str, req: ConflictResolutionRequest) -> Dict[str, Any]:
        conflict = self.repo.get_conflict(conflict_id)
        if not conflict:
            raise ValueError(f"Conflict {conflict_id} not found.")

        mem_a = self.repo.get_memory(conflict.memory_a_id)
        mem_b = self.repo.get_memory(conflict.memory_b_id)
        if not mem_a or not mem_b:
            raise ValueError("Conflicting memory records not found.")

        choice = req.resolution.strip().lower()
        if choice not in {"keep_a", "keep_b", "coexist", "dismiss"}:
            raise ValueError("resolution must be one of: keep_a, keep_b, coexist, dismiss")

        now_iso = datetime.now(timezone.utc).isoformat()
        explanation = req.explanation or f"Manually resolved conflict using option '{choice}'."

        try:
            with self.repo.db.transaction():
                if choice == "keep_a":
                    self.repo.transition_memory_state(mem_a.id, status=MemoryStatus.ACTIVE)
                    self.repo.transition_memory_state(mem_b.id, status=MemoryStatus.HISTORICAL, valid_to=now_iso)
                    self.repo.create_relation(mem_a.id, mem_b.id, RelationType.SUPERSEDES)
                    new_status = ConflictStatus.RESOLVED_KEEP_A
                    primary_id, affected_id = mem_a.id, mem_b.id
                    action = ResolutionAction.UPDATE
                elif choice == "keep_b":
                    self.repo.transition_memory_state(mem_b.id, status=MemoryStatus.ACTIVE)
                    self.repo.transition_memory_state(mem_a.id, status=MemoryStatus.HISTORICAL, valid_to=now_iso)
                    self.repo.create_relation(mem_b.id, mem_a.id, RelationType.SUPERSEDES)
                    new_status = ConflictStatus.RESOLVED_KEEP_B
                    primary_id, affected_id = mem_b.id, mem_a.id
                    action = ResolutionAction.UPDATE
                elif choice == "coexist":
                    self.repo.transition_memory_state(
                        mem_a.id,
                        status=MemoryStatus.ACTIVE,
                        context=req.context_a or mem_a.context,
                    )
                    self.repo.transition_memory_state(
                        mem_b.id,
                        status=MemoryStatus.ACTIVE,
                        context=req.context_b or mem_b.context,
                    )
                    self.repo.create_relation(mem_b.id, mem_a.id, RelationType.RELATED_TO)
                    new_status = ConflictStatus.RESOLVED_COEXIST
                    primary_id, affected_id = mem_b.id, mem_a.id
                    action = ResolutionAction.COEXIST
                else:
                    new_status = ConflictStatus.DISMISSED
                    primary_id, affected_id = mem_b.id, mem_a.id
                    action = ResolutionAction.FLAG

                updated_conflict = self.repo.update_conflict_status(conflict_id, new_status, explanation=explanation)
                op = self.repo.create_operation(
                    new_memory_id=primary_id,
                    action=action,
                    affected_memory_ids=[affected_id],
                    explanation=f"Manual conflict resolution ({new_status.value}): {explanation}",
                    confidence_score=0.95,
                )
                self.graph_store.rebuild()
        except Exception:
            self._safe_reconcile_indexes()
            raise
        return {
            "conflict": updated_conflict.model_dump() if updated_conflict else None,
            "operation": op.model_dump(),
        }
