"""Hybrid candidate memory retrieval combining structured filters, FAISS similarity, and temporal bounds."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
import re
from typing import List, Optional, Tuple

from backend.core.entity_resolver import EntityResolver, normalize_entity_key
from backend.core.temporal_engine import TemporalEngine, parse_query_time_range
from backend.models.memory import MemoryRecord, MemoryStatus
from backend.providers.gemini_provider import normalize_attribute_name
from backend.storage.memory_repository import MemoryRepository
from backend.storage.vector_store import VectorStore

_TIMELESS_EVENT_ATTRIBUTES = frozenset({"start_date"})


@dataclass
class RetrievedCandidate:
    memory: MemoryRecord
    score: float
    match_signals: List[str]


class MemoryRetriever:
    """Retrieves candidate memories using structured + semantic + temporal signals."""

    def __init__(
        self,
        repo: MemoryRepository,
        entity_resolver: EntityResolver,
        vector_store: VectorStore,
        similarity_threshold: float = 0.72,
    ) -> None:
        self.repo = repo
        self.entity_resolver = entity_resolver
        self.vector_store = vector_store
        self.similarity_threshold = similarity_threshold

    @staticmethod
    def format_memory_for_embedding(entity_name: str, attribute: str, value: str, context: str = "general") -> str:
        return f"{entity_name} {attribute.replace('_', ' ')} {value} ({context})".strip()

    def retrieve_for_ingestion(
        self,
        entity_id: str,
        attribute: str,
        value: str,
        context: str = "general",
        top_k: int = 10,
    ) -> List[RetrievedCandidate]:
        """Find candidate existing memories relevant to an incoming fact before resolution."""
        candidates_map: dict[str, RetrievedCandidate] = {}

        # 1. Exact entity + attribute lookup (authoritative structured lookup)
        exact_attr_memories = self.repo.find_candidate_memories(entity_id=entity_id, attribute=attribute)
        for mem in exact_attr_memories:
            signals = ["entity_exact", "attribute_exact"]
            score = 0.88
            if mem.context == context:
                signals.append("context_match")
                score += 0.08
            if mem.status == MemoryStatus.ACTIVE:
                score += 0.04
            candidates_map[mem.id] = RetrievedCandidate(memory=mem, score=score, match_signals=signals)

        # 2. Same entity, any attribute (catches e.g. attribute phrasing variations on same entity)
        attr_canon = normalize_attribute_name(attribute)
        entity_memories = self.repo.find_candidate_memories(entity_id=entity_id)
        for mem in entity_memories:
            if mem.id not in candidates_map:
                if attr_canon and normalize_attribute_name(mem.attribute) == attr_canon:
                    signals = ["entity_exact", "attribute_exact"]
                    score = 0.88
                    if mem.context == context:
                        signals.append("context_match")
                        score += 0.08
                    if mem.status == MemoryStatus.ACTIVE:
                        score += 0.04
                    candidates_map[mem.id] = RetrievedCandidate(memory=mem, score=score, match_signals=signals)
                else:
                    candidates_map[mem.id] = RetrievedCandidate(
                        memory=mem,
                        score=0.55,
                        match_signals=["entity_exact"],
                    )

        # 3. Semantic search via FAISS (never merges different entities automatically, only surfaces candidates)
        query_text = f"{attribute} {value} {context}".strip()
        mem_entity = self.repo.get_entity(entity_id)
        if mem_entity:
            query_text = f"{mem_entity.canonical_name} {query_text}"

        sem_hits = self.vector_store.search(query_text, top_k=top_k)
        for mid, sim_score in sem_hits:
            if sim_score < max(0.35, self.similarity_threshold * 0.55):
                continue
            mem = self.repo.get_memory(mid)
            if not mem:
                continue
            # Restrict semantic candidates to same entity unless attribute matches and entity aliases overlap
            if mem.entity_id != entity_id:
                continue
            if mid in candidates_map:
                candidates_map[mid].score = min(1.0, candidates_map[mid].score + sim_score * 0.1)
                candidates_map[mid].match_signals.append(f"semantic:{sim_score:.2f}")
            else:
                candidates_map[mid] = RetrievedCandidate(
                    memory=mem,
                    score=sim_score * 0.75,
                    match_signals=[f"semantic:{sim_score:.2f}"],
                )

        ranked = sorted(candidates_map.values(), key=lambda c: c.score, reverse=True)
        return ranked[:top_k]

    def retrieve_for_query(
        self,
        question: str,
        entity_mention: Optional[str] = None,
        attribute: Optional[str] = None,
        context: Optional[str] = None,
        as_of: Optional[str] = None,
        intent: str = "current",
        top_k: int = 10,
    ) -> List[RetrievedCandidate]:
        """Context-aware and temporal-aware retrieval for answering user queries."""
        scored: dict[str, RetrievedCandidate] = {}

        # Step 1: Resolve entity mentions if provided
        matched_entity_ids: dict[str, float] = {}
        if entity_mention:
            for ent, ent_conf in self.entity_resolver.find_matching_entities(entity_mention):
                matched_entity_ids[ent.id] = ent_conf

        # Also scan all entities whose canonical name or alias appears directly in question
        q_norm = normalize_entity_key(question)
        q_lower = question.lower()
        for ent in self.repo.list_entities():
            ent_norm = normalize_entity_key(ent.canonical_name)
            if (
                ent.canonical_name.lower() in q_lower
                or (ent_norm and re.search(rf"(?<!\w){re.escape(ent_norm)}(?!\w)", q_norm))
            ) and ent.id not in matched_entity_ids:
                matched_entity_ids[ent.id] = 0.96
            else:
                for alias in ent.aliases:
                    alias_norm = normalize_entity_key(alias)
                    if (
                        alias.lower() in q_lower
                        or (alias_norm and re.search(rf"(?<!\w){re.escape(alias_norm)}(?!\w)", q_norm))
                    ) and ent.id not in matched_entity_ids:
                        matched_entity_ids[ent.id] = 0.92
                        break

        # Step 2: Structured retrieval from SQLite
        all_memories = self.repo.list_memories(limit=1000)
        for mem in all_memories:
            signals: List[str] = []
            score = 0.0

            if matched_entity_ids:
                if mem.entity_id in matched_entity_ids:
                    score += 0.50 * matched_entity_ids[mem.entity_id]
                    signals.append("entity_match")
                else:
                    continue

            if attribute:
                from backend.core.answer_generator import _ATTRIBUTE_EQUIVALENCE_GROUPS, _extract_explicit_count

                q_attr_canon = normalize_attribute_name(attribute)
                m_attr_canon = normalize_attribute_name(mem.attribute)
                q_equiv = _ATTRIBUTE_EQUIVALENCE_GROUPS.get(q_attr_canon or "", q_attr_canon)
                m_equiv = _ATTRIBUTE_EQUIVALENCE_GROUPS.get(m_attr_canon or "", m_attr_canon)
                if q_attr_canon and (m_attr_canon == q_attr_canon or q_equiv == m_equiv):
                    score += 0.30
                    signals.append("attribute_match")
                elif q_attr_canon == "developer_count" and m_attr_canon in {"maintainer", "maintainers", "maintenance_team"}:
                    if _extract_explicit_count(mem.value) is not None:
                        score += 0.24
                        signals.append("attribute_explicit_count_match")
                elif attribute.lower() in mem.attribute.lower() or mem.attribute.lower() in attribute.lower():
                    score += 0.15
                    signals.append("attribute_partial")

            if context:
                if mem.context.lower() == context.lower():
                    score += 0.18
                    signals.append("context_match")
                elif mem.context != "general":
                    score -= 0.12

            if score > 0 or not matched_entity_ids:
                if not matched_entity_ids:
                    # Token overlap fallback when no named entity was extracted
                    q_tokens = set(q_lower.split())
                    m_tokens = set(f"{mem.entity_name or ''} {mem.attribute} {mem.value} {mem.context}".lower().split())
                    overlap = len(q_tokens & m_tokens)
                    if overlap > 0:
                        score += min(0.45, overlap * 0.12)
                        signals.append("lexical_match")

                if score > 0:
                    scored[mem.id] = RetrievedCandidate(memory=mem, score=score, match_signals=signals)

        # Step 3: FAISS semantic candidates
        for mid, sim_score in self.vector_store.search(question, top_k=top_k):
            mem = self.repo.get_memory(mid)
            if not mem:
                continue
            if matched_entity_ids and mem.entity_id not in matched_entity_ids:
                continue
            if mid in scored:
                scored[mid].score += sim_score * 0.25
                scored[mid].match_signals.append(f"faiss:{sim_score:.2f}")
            elif sim_score >= max(0.30, self.similarity_threshold * 0.5):
                scored[mid] = RetrievedCandidate(
                    memory=mem,
                    score=sim_score * 0.45,
                    match_signals=[f"faiss:{sim_score:.2f}"],
                )

        # Step 4: Temporal filtering
        candidates = list(scored.values())
        filtered: List[RetrievedCandidate] = []
        time_range: Optional[Tuple[datetime, datetime]] = parse_query_time_range(as_of) if as_of else None

        for cand in candidates:
            mem = cand.memory
            if intent == "uncertain":
                if mem.status in (MemoryStatus.DISPUTED, MemoryStatus.UNCERTAIN):
                    cand.score += 0.25
                    cand.match_signals.append("uncertain_status")
                    filtered.append(cand)
                continue

            if intent == "timeline":
                cand.match_signals.append("timeline_included")
                filtered.append(cand)
                continue

            if time_range is not None:
                start, end = time_range
                if TemporalEngine.overlaps_range(mem, start, end):
                    cand.score += 0.20
                    if mem.valid_from is not None:
                        cand.score += 0.12
                        cand.match_signals.append("explicit_temporal_bounds")
                    if mem.status in (MemoryStatus.UNCERTAIN, MemoryStatus.DISPUTED):
                        cand.score -= 0.20
                    cand.score += mem.confidence_score * 0.20
                    cand.match_signals.append("temporal_range_match")
                    filtered.append(cand)
                continue

            if intent == "historical":
                # Prefer historical facts when no specific date was extracted,
                # while keeping timeless origin attributes like start_date eligible when ACTIVE.
                m_attr_canon = normalize_attribute_name(mem.attribute)
                if mem.status == MemoryStatus.HISTORICAL:
                    cand.score += 0.20 + mem.confidence_score * 0.20
                    cand.match_signals.append("historical_status")
                    filtered.append(cand)
                elif mem.valid_to is not None:
                    cand.score += 0.10 + mem.confidence_score * 0.15
                    filtered.append(cand)
                elif m_attr_canon in _TIMELESS_EVENT_ATTRIBUTES and mem.status == MemoryStatus.ACTIVE:
                    cand.score += 0.15 + mem.confidence_score * 0.15
                    cand.match_signals.append("timeless_origin_attribute")
                    filtered.append(cand)
                continue

            # Default: current state query -> exclude HISTORICAL memories
            if TemporalEngine.is_valid_at(mem, as_of=None):
                if mem.status == MemoryStatus.ACTIVE:
                    cand.score += 0.15
                elif mem.status == MemoryStatus.UNCERTAIN:
                    cand.score -= 0.15
                cand.score += mem.confidence_score * 0.15
                cand.match_signals.append("currently_valid")
                filtered.append(cand)

        # If historical query with no time_range yielded nothing, fall back to returning all matched records sorted
        if not filtered and intent == "historical" and time_range is None and candidates:
            filtered = candidates

        filtered.sort(key=lambda c: (c.score, c.memory.confidence_score), reverse=True)
        return filtered[:top_k]
