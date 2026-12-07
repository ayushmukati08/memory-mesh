"""Context-aware and temporal memory query service."""

from __future__ import annotations

from contextlib import nullcontext
import re
import time
from typing import Any, Dict, List, Optional, Tuple

from backend.core.answer_generator import AnswerGenerator, _UNRESOLVED_PRONOUN_KEYS
from backend.core.entity_resolver import normalize_entity_key
from backend.core.memory_retriever import MemoryRetriever
from backend.models.conflict import ConflictStatus
from backend.providers.base import BaseReasoningProvider
from backend.providers.gemini_provider import is_current_time_reference
from backend.storage.memory_repository import MemoryRepository

_QUESTION_PRONOUN_RE = re.compile(
    r"\b(?:it|its|they|them|their|he|him|his|she|her|that project|this project|that system|the system|that team|the team)\b",
    re.IGNORECASE,
)
_PERSON_PRONOUNS = frozenset({"he", "him", "his", "she", "her"})
_UNQUALIFIED_SUBUNIT_RE = re.compile(
    r"^(?:the\s+)?([a-z0-9_-]+(?:\s+[a-z0-9_-]+){0,2}\s+(?:team|squad|group|unit|division|department))$"
)


class RetrievalService:
    """Handles question parsing, structured+semantic+temporal retrieval, and answer synthesis."""

    def __init__(
        self,
        repo: MemoryRepository,
        provider: BaseReasoningProvider,
        retriever: MemoryRetriever,
        answer_generator: AnswerGenerator,
        max_retrieved_memories: int = 10,
    ) -> None:
        self.repo = repo
        self.provider = provider
        self.retriever = retriever
        self.answer_generator = answer_generator
        self.max_retrieved_memories = max_retrieved_memories

    def _extract_recent_conversation_entities(
        self,
        conversation_history: Optional[List[Dict[str, Any]]],
    ) -> Tuple[List[str], bool]:
        """Return candidate entity names from the most recent entity-bearing turn and whether that turn was ambiguous."""
        if not conversation_history:
            return [], False

        for msg in reversed(conversation_history):
            resp = msg.get("response") or {}
            turn_entities: List[str] = []
            seen_keys = set()

            for mem in resp.get("memories_used") or []:
                ename = str(mem.get("entity_name") or "").strip()
                ekey = normalize_entity_key(ename)
                if ename and ekey and ekey not in _UNRESOLVED_PRONOUN_KEYS and ekey not in seen_keys:
                    seen_keys.add(ekey)
                    turn_entities.append(ename)

            q_ent = str((resp.get("query_intent") or {}).get("entity") or "").strip()
            q_key = normalize_entity_key(q_ent)
            if q_ent and q_key and q_key not in _UNRESOLVED_PRONOUN_KEYS and q_key not in seen_keys:
                # Only append query_intent entity if memories_used didn't establish a different canonical subunit/entity
                if not turn_entities:
                    seen_keys.add(q_key)
                    turn_entities.append(q_ent)

            if turn_entities:
                return turn_entities, len(turn_entities) > 1

            # Also scan previous question for explicit known entity mentions if turn abstained
            prev_q = str(msg.get("question") or "").strip()
            if prev_q:
                prev_q_norm = normalize_entity_key(prev_q)
                found_in_q: List[str] = []
                for ent in self.repo.list_entities():
                    ekey = normalize_entity_key(ent.canonical_name)
                    if ekey and re.search(rf"(?<!\w){re.escape(ekey)}(?!\w)", prev_q_norm):
                        found_in_q.append(ent.canonical_name)
                if found_in_q:
                    return found_in_q, len(found_in_q) > 1

        return [], False

    def _entities_connected_in_repo(self, parent_id: str, subunit_id: str) -> bool:
        """Verify stored memories connect parent and subunit via shared source or shared active attribute value."""
        parent_mems = self.repo.find_candidate_memories(entity_id=parent_id)
        subunit_mems = self.repo.find_candidate_memories(entity_id=subunit_id)
        if not parent_mems or not subunit_mems:
            return False

        parent_sources = {m.source_id for m in parent_mems}
        subunit_sources = {m.source_id for m in subunit_mems}
        if parent_sources & subunit_sources:
            return True

        parent_vals = {m.value.strip().lower() for m in parent_mems if m.value and m.value.strip()}
        subunit_vals = {m.value.strip().lower() for m in subunit_mems if m.value and m.value.strip()}
        return bool(parent_vals & subunit_vals)

    def _resolve_conversational_and_subunit_entity(
        self,
        question: str,
        intent: Dict[str, Any],
        conversation_history: Optional[List[Dict[str, Any]]],
    ) -> Optional[str]:
        """Resolve unresolved pronouns from same-conversation history and scoped subunit references.

        Returns an abstention reason if an unresolved or ambiguous pronoun cannot be safely resolved.
        """
        raw_entity = str(intent.get("entity") or "").strip()
        entity_key = normalize_entity_key(raw_entity) if raw_entity else ""
        pronoun_match = _QUESTION_PRONOUN_RE.search(question)
        has_pronoun = bool(pronoun_match) or (entity_key in _UNRESOLVED_PRONOUN_KEYS)

        # 1. Pronoun resolution strictly from same-conversation history
        if entity_key in _UNRESOLVED_PRONOUN_KEYS or (not raw_entity and pronoun_match):
            recent_entities, is_ambiguous = self._extract_recent_conversation_entities(conversation_history)
            if not recent_entities or is_ambiguous:
                return (
                    "The pronoun reference in your question is ambiguous or lacks an established entity "
                    "in this conversation. Please specify the entity name."
                )

            candidate_name = recent_entities[0]
            matched_ents = self.retriever.entity_resolver.find_matching_entities(candidate_name)
            matched_ent = matched_ents[0][0] if matched_ents else None
            matched_pronoun = (pronoun_match.group(0).lower() if pronoun_match else entity_key)
            if matched_pronoun in _PERSON_PRONOUNS and matched_ent is not None:
                if matched_ent.entity_type.strip().lower() != "person":
                    return (
                        f"Pronoun '{matched_pronoun}' does not match non-person entity '{candidate_name}'."
                    )

            intent["entity"] = matched_ent.canonical_name if matched_ent else candidate_name
            intent["resolved_from_conversation"] = True
            raw_entity = intent["entity"]
            entity_key = normalize_entity_key(raw_entity)

        # 2. Scoped partial subunit resolution (e.g. "frontend team" -> "Project Atlas frontend team")
        if entity_key:
            all_entities = self.repo.list_entities()
            exact_match = any(
                normalize_entity_key(ent.canonical_name) == entity_key
                or any(normalize_entity_key(a) == entity_key for a in ent.aliases)
                for ent in all_entities
            )
            if not exact_match:
                m_sub = _UNQUALIFIED_SUBUNIT_RE.match(entity_key)
                if m_sub:
                    subunit_core = m_sub.group(1)
                    suffix = f" {subunit_core}"
                    candidate_subunits = [
                        ent
                        for ent in all_entities
                        if normalize_entity_key(ent.canonical_name).endswith(suffix)
                    ]
                    if candidate_subunits:
                        recent_entities, is_ambiguous = self._extract_recent_conversation_entities(conversation_history)
                        if recent_entities and not is_ambiguous:
                            parent_key = normalize_entity_key(recent_entities[0])
                            for ent in candidate_subunits:
                                if normalize_entity_key(ent.canonical_name) == f"{parent_key}{suffix}":
                                    intent["entity"] = ent.canonical_name
                                    intent["resolved_subunit_from_context"] = True
                                    return None

                        if len(candidate_subunits) == 1:
                            sub_ent = candidate_subunits[0]
                            sub_key = normalize_entity_key(sub_ent.canonical_name)
                            parent_prefix = sub_key[: -len(suffix)].strip()
                            parent_ent = next(
                                (e for e in all_entities if normalize_entity_key(e.canonical_name) == parent_prefix),
                                None,
                            )
                            if parent_ent is not None and self._entities_connected_in_repo(parent_ent.id, sub_ent.id):
                                intent["entity"] = sub_ent.canonical_name
                                intent["resolved_subunit_from_relationship"] = True
                                return None

        return None

    def answer_question(
        self,
        question: str,
        as_of: Optional[str] = None,
        context: Optional[str] = None,
        reference_date: Optional[str] = None,
        conversation_history: Optional[List[Dict[str, Any]]] = None,
    ) -> Dict[str, Any]:
        if not question or not question.strip():
            raise ValueError("Question must not be empty.")

        start_time = time.perf_counter()
        budget_ctx = (
            self.provider.query_budget()
            if hasattr(self.provider, "query_budget")
            else nullcontext()
        )
        with budget_ctx:
            intent = self.provider.parse_query(question.strip(), reference_date=reference_date)

            effective_as_of = as_of or intent.get("time_reference")
            if is_current_time_reference(effective_as_of):
                effective_as_of = None
            if is_current_time_reference(intent.get("time_reference")):
                intent["time_reference"] = None
            if effective_as_of:
                intent["time_reference"] = effective_as_of
            effective_context = context or intent.get("context")
            if effective_as_of and intent.get("intent") == "current":
                intent["intent"] = "historical"

            abstain_reason = self._resolve_conversational_and_subunit_entity(
                question.strip(),
                intent,
                conversation_history,
            )
            if abstain_reason:
                elapsed_ms = (time.perf_counter() - start_time) * 1000.0
                self.repo.log_retrieval(
                    query_text=question.strip(),
                    as_of=effective_as_of,
                    context=effective_context,
                    retrieved_count=0,
                    latency_ms=elapsed_ms,
                )
                return {
                    "answer": f"Insufficient evidence in stored memories to answer this question. {abstain_reason}",
                    "answerable": False,
                    "evidence_memory_ids": [],
                    "reasoning_summary": abstain_reason,
                    "rejected_evidence": [],
                    "memories_used": [],
                    "sources": [],
                    "confidence": 0.0,
                    "conflicts": [],
                    "uncertainty_warnings": [abstain_reason],
                    "uncertain": True,
                    "query_intent": intent,
                    "answer_generation_method": "ambiguous_or_unresolved_reference",
                }

            candidates = self.retriever.retrieve_for_query(
                question=question.strip(),
                entity_mention=intent.get("entity"),
                attribute=intent.get("attribute"),
                context=effective_context,
                as_of=effective_as_of,
                intent=intent.get("intent", "current"),
                top_k=self.max_retrieved_memories,
            )

            enriched_memories: List[Dict[str, Any]] = []
            memory_ids_used = set()
            for cand in candidates:
                m = cand.memory
                memory_ids_used.add(m.id)
                src = self.repo.get_source(m.source_id)
                item = m.model_dump()
                item["retrieval_score"] = round(cand.score, 3)
                item["match_signals"] = cand.match_signals
                if src:
                    item["source_name"] = src.source_name
                    item["source_type"] = src.source_type
                    item["source_timestamp"] = src.source_timestamp
                    item["original_content"] = src.original_content
                enriched_memories.append(item)

            # Find unresolved conflicts touching any retrieved memory
            all_unresolved = self.repo.list_conflicts(status=ConflictStatus.UNRESOLVED.value)
            relevant_conflicts = [
                c.model_dump()
                for c in all_unresolved
                if c.memory_a_id in memory_ids_used or c.memory_b_id in memory_ids_used
            ]

            response = self.answer_generator.generate(
                question=question.strip(),
                memories=enriched_memories,
                conflicts=relevant_conflicts,
                query_intent=intent,
            )

        elapsed_ms = (time.perf_counter() - start_time) * 1000.0
        self.repo.log_retrieval(
            query_text=question.strip(),
            as_of=effective_as_of,
            context=effective_context,
            retrieved_count=len(enriched_memories),
            latency_ms=elapsed_ms,
        )
        return response
