"""Evidence-backed answer generation and deterministic Python evidence validation."""

from __future__ import annotations

import re
from typing import TYPE_CHECKING, Any, Dict, List, Optional, Tuple

from backend.core.entity_resolver import normalize_entity_key
from backend.core.temporal_engine import TemporalEngine, parse_query_time_range
from backend.models.memory import MemoryRecord, MemoryStatus
from backend.providers.base import BaseReasoningProvider
from backend.providers.gemini_provider import (
    ATTRIBUTE_SYNONYMS,
    normalize_attribute_name,
    normalize_snake_case,
)

if TYPE_CHECKING:
    from backend.core.entity_resolver import EntityResolver


GENERIC_PLACEHOLDER_ATTRIBUTES = frozenset({"attribute_value", "statement", "description"})
_TIMELESS_EVENT_ATTRIBUTES = frozenset({"start_date"})
_DESCRIPTIVE_COUNT_ATTRIBUTES = frozenset({"maintainer", "maintainers", "maintenance_team"})
_ATTRIBUTE_EQUIVALENCE_GROUPS = {
    "cloud_provider": "deployment_platform",
    "deployment_platform": "deployment_platform",
    "cloud_platform": "deployment_platform",
}
_UNRESOLVED_PRONOUN_KEYS = frozenset(
    {
        "it",
        "its",
        "they",
        "them",
        "their",
        "he",
        "him",
        "his",
        "she",
        "her",
        "that",
        "this",
        "that project",
        "the project",
        "this project",
        "that system",
        "the system",
        "that service",
        "the service",
        "that team",
        "the team",
        "that entity",
        "the entity",
    }
)
_NUMBER_WORDS: Dict[str, int] = {
    "zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
    "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
    "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15,
    "sixteen": 16, "seventeen": 17, "eighteen": 18, "nineteen": 19, "twenty": 20,
    "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70,
    "eighty": 80, "ninety": 90, "hundred": 100,
}
_COUNT_UNIT_PATTERN = r"(?:developers?|devs?|engineers?|maintainers?|members?|people|persons|contributors?|staff)"


def _extract_explicit_count(value: Optional[str]) -> Optional[int]:
    """Extract an explicit integer count paired with a team/developer noun, or None if vague."""
    if not value or not isinstance(value, str):
        return None
    low = value.strip().lower()
    if not low:
        return None
    if re.search(r"\b(?:several|few|many|some|multiple|various|numerous|unknown|around|approx)\b", low):
        # Allow "around" only if not paired with an exact number; actually keep vague hedging rejected
        return None

    # Standalone number like "5" or "two"
    if re.fullmatch(r"\d+", low):
        return int(low)
    if low in _NUMBER_WORDS:
        return _NUMBER_WORDS[low]

    # "<number> <unit>" or "<number>-<unit>" (e.g. "team of five developers", "5 engineers")
    word_alt = "|".join(sorted(_NUMBER_WORDS.keys(), key=len, reverse=True))
    m_num = re.search(rf"\b(\d+|{word_alt})(?:\s*[- ]\s*|\s+){_COUNT_UNIT_PATTERN}\b", low)
    if m_num:
        tok = m_num.group(1).strip()
        if tok.isdigit():
            return int(tok)
        if tok in _NUMBER_WORDS:
            return _NUMBER_WORDS[tok]

    # Hyphenated compound e.g. "twenty-five developers"
    m_comp = re.search(rf"\b(twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety)-(one|two|three|four|five|six|seven|eight|nine)\s+{_COUNT_UNIT_PATTERN}\b", low)
    if m_comp:
        return _NUMBER_WORDS[m_comp.group(1)] + _NUMBER_WORDS[m_comp.group(2)]

    return None


def _to_memory_record(mem: Dict[str, Any]) -> MemoryRecord:
    raw_status = mem.get("status", MemoryStatus.ACTIVE.value)
    status = raw_status if isinstance(raw_status, MemoryStatus) else MemoryStatus(str(raw_status))
    return MemoryRecord(
        id=str(mem.get("id", "")),
        entity_id=str(mem.get("entity_id", "")),
        entity_name=mem.get("entity_name"),
        attribute=str(mem.get("attribute", "")),
        value=str(mem.get("value", "")),
        context=str(mem.get("context", "general")),
        valid_from=mem.get("valid_from"),
        valid_to=mem.get("valid_to"),
        observed_at=str(mem.get("observed_at", "")),
        recorded_at=str(mem.get("recorded_at", "")),
        confidence_score=float(mem.get("confidence_score", 0.5)),
        status=status,
        source_id=str(mem.get("source_id", "")),
    )


def _canonicalize_attribute(raw_attr: Optional[str]) -> Optional[str]:
    if not raw_attr or not isinstance(raw_attr, str):
        return None
    canonical = normalize_attribute_name(raw_attr)
    return canonical or None


def _is_broad_summary_question(question: Optional[str]) -> bool:
    if not question:
        return False
    lowered = question.strip().lower()
    broad_markers = (
        "tell me about",
        "summarize",
        "summary of",
        "overview of",
        "what do you know about",
        "everything about",
        "list all",
        "show all",
    )
    return any(marker in lowered for marker in broad_markers)


def _attributes_compatible(
    query_attr: Optional[str],
    mem_attr: Optional[str],
    query_intent_type: Optional[str] = None,
    question: Optional[str] = None,
    mem_value: Optional[str] = None,
) -> bool:
    """Require exact canonical attribute equality; never let null attributes bypass specific queries."""
    q_canon = _canonicalize_attribute(query_attr)
    if not q_canon:
        intent_norm = str(query_intent_type or "current").strip().lower()
        if intent_norm == "timeline":
            return True
        if intent_norm == "general" and _is_broad_summary_question(question):
            return True
        return False

    m_canon = _canonicalize_attribute(mem_attr)
    if not m_canon:
        return False

    if q_canon not in GENERIC_PLACEHOLDER_ATTRIBUTES and m_canon in GENERIC_PLACEHOLDER_ATTRIBUTES:
        return False

    if q_canon == m_canon:
        return True

    q_equiv = _ATTRIBUTE_EQUIVALENCE_GROUPS.get(q_canon, q_canon)
    m_equiv = _ATTRIBUTE_EQUIVALENCE_GROUPS.get(m_canon, m_canon)
    if q_equiv == m_equiv:
        return True

    # Narrow semantic compatibility: developer_count query can match descriptive maintainer fact
    # ONLY when mem_value explicitly states an interpretable developer/member count.
    if q_canon == "developer_count" and m_canon in _DESCRIPTIVE_COUNT_ATTRIBUTES:
        return _extract_explicit_count(mem_value) is not None

    return False


def _is_memory_eligible(
    mem: Dict[str, Any],
    query_intent: Dict[str, Any],
    entity_resolver: Optional["EntityResolver"] = None,
    question: Optional[str] = None,
) -> Tuple[bool, str]:
    """Deterministically verify whether a retrieved memory is eligible to support the query."""
    # 1. Strict entity compatibility (no substring matching; no blind signal override)
    q_entity = query_intent.get("entity")
    if q_entity and str(q_entity).strip():
        q_key = normalize_entity_key(str(q_entity))
        if q_key in _UNRESOLVED_PRONOUN_KEYS:
            return False, f"unresolved_pronoun_entity:{q_entity}"
        candidate_keys = set()

        m_entity = mem.get("entity_name")
        if isinstance(m_entity, str) and m_entity.strip():
            k = normalize_entity_key(m_entity)
            if k:
                candidate_keys.add(k)

        for alias in mem.get("entity_aliases") or []:
            if isinstance(alias, str) and alias.strip():
                k = normalize_entity_key(alias)
                if k:
                    candidate_keys.add(k)

        if entity_resolver is not None and mem.get("entity_id"):
            ent_rec = entity_resolver.repo.get_entity(str(mem["entity_id"]))
            if ent_rec is not None:
                k_canon = normalize_entity_key(ent_rec.canonical_name)
                if k_canon:
                    candidate_keys.add(k_canon)
                for alias in ent_rec.aliases:
                    k_alias = normalize_entity_key(alias)
                    if k_alias:
                        candidate_keys.add(k_alias)

        if not candidate_keys:
            return False, "missing_entity_identity"
        if q_key not in candidate_keys:
            return False, f"entity_mismatch:{m_entity or mem.get('entity_id') or 'unknown'}"

    # 2. Strict attribute compatibility (null attribute cannot bypass filtering on specific questions)
    q_attr = query_intent.get("attribute")
    intent = str(query_intent.get("intent") or "current").strip().lower()
    if not _attributes_compatible(
        q_attr,
        mem.get("attribute"),
        query_intent_type=intent,
        question=question,
        mem_value=mem.get("value"),
    ):
        if not _canonicalize_attribute(q_attr):
            return False, "missing_query_attribute"
        return False, f"attribute_mismatch:{mem.get('attribute')}"

    # 3. Context compatibility
    q_ctx = normalize_snake_case(query_intent.get("context"))
    m_ctx = normalize_snake_case(mem.get("context"))
    if q_ctx and q_ctx != "general" and m_ctx and m_ctx != "general" and q_ctx != m_ctx:
        return False, f"context_mismatch:{mem.get('context')}"

    # 4. Temporal validity & intent eligibility
    time_ref = query_intent.get("time_reference")
    mem_record = _to_memory_record(mem)

    if intent == "current":
        if not TemporalEngine.is_valid_at(mem_record, as_of=None):
            return False, f"temporally_ineligible_for_current:{mem_record.status.value}"
    elif intent == "historical":
        m_attr_canon = _canonicalize_attribute(mem.get("attribute"))
        if time_ref:
            rng = parse_query_time_range(str(time_ref))
            if rng is not None:
                if not TemporalEngine.overlaps_range(mem_record, rng[0], rng[1]):
                    return False, f"outside_requested_time_range:{time_ref}"
            else:
                if mem_record.status != MemoryStatus.HISTORICAL and mem_record.valid_to is None:
                    if not (m_attr_canon in _TIMELESS_EVENT_ATTRIBUTES and mem_record.status == MemoryStatus.ACTIVE):
                        return False, "active_record_ineligible_for_historical"
        else:
            if mem_record.status == MemoryStatus.ACTIVE and mem_record.valid_to is None:
                if m_attr_canon not in _TIMELESS_EVENT_ATTRIBUTES:
                    return False, "current_active_record_ineligible_for_historical"
    elif intent == "uncertain":
        if mem_record.status not in (MemoryStatus.DISPUTED, MemoryStatus.UNCERTAIN):
            return False, f"non_uncertain_status:{mem_record.status.value}"

    return True, "eligible"


def filter_eligible_memories(
    memories: List[Dict[str, Any]],
    query_intent: Dict[str, Any],
    entity_resolver: Optional["EntityResolver"] = None,
    question: Optional[str] = None,
) -> Tuple[List[Dict[str, Any]], List[Dict[str, str]]]:
    """Filter retrieved memories down to those strictly eligible for the query intent."""
    eligible_list: List[Dict[str, Any]] = []
    rejected_list: List[Dict[str, str]] = []
    for mem in memories:
        mid = str(mem.get("id") or "")
        eligible, reason = _is_memory_eligible(
            mem, query_intent, entity_resolver=entity_resolver, question=question
        )
        if eligible:
            eligible_list.append(mem)
        else:
            rejected_list.append({"memory_id": mid, "reason": reason})
    return eligible_list, rejected_list


class AnswerGenerator:
    """Synthesizes answers with provenance, Python evidence validation, conflict warnings, and uncertainty notices."""

    def __init__(
        self,
        provider: BaseReasoningProvider,
        entity_resolver: Optional["EntityResolver"] = None,
    ) -> None:
        self.provider = provider
        self.entity_resolver = entity_resolver

    def generate(
        self,
        question: str,
        memories: List[Dict[str, Any]],
        conflicts: List[Dict[str, Any]],
        query_intent: Dict[str, Any],
    ) -> Dict[str, Any]:
        if not memories:
            return {
                "answer": (
                    "I could not find reliable stored memories to answer that question. "
                    "No matching active or historical records were found."
                ),
                "answerable": False,
                "evidence_memory_ids": [],
                "reasoning_summary": "No matching active or historical records were retrieved.",
                "memories_used": [],
                "sources": [],
                "confidence": 0.0,
                "conflicts": conflicts,
                "uncertainty_warnings": ["No verified memories matched the query."],
                "uncertain": True,
                "query_intent": query_intent,
                "answer_generation_method": "no_matching_memories",
            }

        # Stage 1: Evidence selection & answerability assessment
        two_stage_provider = (
            hasattr(self.provider, "select_evidence")
            and hasattr(self.provider, "generate_grounded_answer")
        )
        if two_stage_provider:
            raw_res = self.provider.select_evidence(
                question=question,
                memories=memories,
                conflicts=conflicts,
                query_intent=query_intent,
                entity_resolver=self.entity_resolver,
            )
            model_answerable = bool(raw_res.get("answerable", False))
            candidate_evidence_ids = list(raw_res.get("evidence_memory_ids") or [])
            reasoning_summary = str(raw_res.get("reasoning_summary") or "").strip()
            selection_method = str(raw_res.get("generation_method") or "provider:unknown")
            answer_text = ""
        elif hasattr(self.provider, "generate_structured_answer"):
            try:
                raw_res = self.provider.generate_structured_answer(
                    question=question,
                    memories=memories,
                    conflicts=conflicts,
                    query_intent=query_intent,
                    entity_resolver=self.entity_resolver,
                )
            except TypeError:
                raw_res = self.provider.generate_structured_answer(
                    question=question,
                    memories=memories,
                    conflicts=conflicts,
                    query_intent=query_intent,
                )
            answer_text = str(raw_res.get("answer") or "").strip()
            model_answerable = bool(raw_res.get("answerable", False))
            candidate_evidence_ids = list(raw_res.get("evidence_memory_ids") or [])
            reasoning_summary = str(raw_res.get("reasoning_summary") or "").strip()
            selection_method = str(raw_res.get("generation_method") or "provider:unknown")
        elif hasattr(self.provider, "generate_answer_with_method"):
            answer_text, selection_method = self.provider.generate_answer_with_method(
                question=question,
                memories=memories,
                conflicts=conflicts,
                query_intent=query_intent,
            )
            model_answerable = bool(answer_text and answer_text.strip())
            candidate_evidence_ids = [m["id"] for m in memories if m.get("id")]
            reasoning_summary = ""
        else:
            answer_text = self.provider.generate_answer(
                question=question,
                memories=memories,
                conflicts=conflicts,
                query_intent=query_intent,
            )
            selection_method = "provider:unknown"
            model_answerable = bool(answer_text and answer_text.strip())
            candidate_evidence_ids = [m["id"] for m in memories if m.get("id")]
            reasoning_summary = ""

        # Stage 2: Deterministic Python evidence validation (deduplicated)
        retrieved_by_id: Dict[str, Dict[str, Any]] = {
            str(m["id"]): m for m in memories if m.get("id")
        }

        validated_evidence: List[Dict[str, Any]] = []
        rejected_evidence: List[Dict[str, str]] = []
        seen_validated_ids = set()

        if model_answerable:
            for ev_id in candidate_evidence_ids:
                if ev_id not in retrieved_by_id:
                    rejected_evidence.append({"memory_id": ev_id, "reason": "not_in_retrieved_memories"})
                    continue
                if ev_id in seen_validated_ids:
                    continue
                mem = retrieved_by_id[ev_id]
                eligible, reason = _is_memory_eligible(
                    mem, query_intent, entity_resolver=self.entity_resolver, question=question
                )
                if eligible:
                    seen_validated_ids.add(ev_id)
                    validated_evidence.append(mem)
                else:
                    rejected_evidence.append({"memory_id": ev_id, "reason": reason})

        # Insufficient / unanswerable / invalid evidence handling (never invokes Stage 3)
        if not model_answerable or not validated_evidence:
            uncertainty_warnings: List[str] = []
            if conflicts:
                uncertainty_warnings.append(
                    f"{len(conflicts)} unresolved conflict(s) affect the retrieved memories."
                )
            uncertainty_warnings.append(
                "Insufficient validated evidence in stored memories to answer this question."
            )

            insufficient_answer = (
                "Insufficient evidence in stored memories to answer this question."
            )
            if not model_answerable and reasoning_summary:
                insufficient_answer = f"{insufficient_answer} {reasoning_summary}"
            elif rejected_evidence and not reasoning_summary:
                reasoning_summary = (
                    "Candidate evidence failed programmatic validation: "
                    + ", ".join(f"{r['memory_id']} ({r['reason']})" for r in rejected_evidence)
                )

            return {
                "answer": insufficient_answer,
                "answerable": False,
                "evidence_memory_ids": [],
                "reasoning_summary": reasoning_summary or "No valid supporting evidence found.",
                "rejected_evidence": rejected_evidence,
                "memories_used": [],
                "sources": [],
                "confidence": 0.0,
                "conflicts": conflicts,
                "uncertainty_warnings": uncertainty_warnings,
                "uncertain": True,
                "query_intent": query_intent,
                "answer_generation_method": selection_method,
            }

        # Aggregate unique sources, conflicts, and confidence strictly from validated evidence
        sources_map: Dict[str, Dict[str, Any]] = {}
        conf_values: List[float] = []
        validated_ids = [str(m["id"]) for m in validated_evidence]
        validated_id_set = set(validated_ids)

        for mem in validated_evidence:
            conf_values.append(float(mem.get("confidence_score", 0.5)))
            src = mem.get("source")
            if src and src.get("id") and src["id"] not in sources_map:
                sources_map[src["id"]] = src
            elif mem.get("source_id") and mem["source_id"] not in sources_map:
                sources_map[mem["source_id"]] = {
                    "source_id": mem["source_id"],
                    "source_type": mem.get("source_type"),
                    "source_name": mem.get("source_name"),
                    "source_timestamp": mem.get("source_timestamp"),
                    "original_content": mem.get("original_content"),
                }

        avg_conf = round(sum(conf_values) / len(conf_values), 3) if conf_values else 0.0

        relevant_conflicts = [
            c
            for c in conflicts
            if c.get("memory_a_id") in validated_id_set
            or c.get("memory_b_id") in validated_id_set
            or not (c.get("memory_a_id") or c.get("memory_b_id"))
        ]
        if relevant_conflicts:
            avg_conf = round(min(avg_conf, 0.55), 3)

        # Stage 3: Final answer generation strictly from validated_evidence (never rejected/unrelated memories)
        if two_stage_provider:
            allow_llm = selection_method != "deterministic_fallback"
            answer_text, generation_method = self.provider.generate_grounded_answer(
                question=question,
                validated_memories=validated_evidence,
                conflicts=relevant_conflicts,
                query_intent=query_intent,
                allow_llm=allow_llm,
            )
        else:
            generation_method = selection_method

        uncertainty_warnings = []
        if relevant_conflicts:
            uncertainty_warnings.append(
                f"{len(relevant_conflicts)} unresolved conflict(s) affect the retrieved memories."
            )
        if any(m.get("status") == MemoryStatus.DISPUTED.value for m in validated_evidence):
            uncertainty_warnings.append(
                "One or more retrieved memories are marked DISPUTED."
            )
        if any(m.get("status") == MemoryStatus.UNCERTAIN.value for m in validated_evidence):
            uncertainty_warnings.append(
                "One or more retrieved memories are marked UNCERTAIN."
            )

        return {
            "answer": answer_text,
            "answerable": True,
            "evidence_memory_ids": validated_ids,
            "reasoning_summary": reasoning_summary,
            "rejected_evidence": rejected_evidence,
            "memories_used": validated_evidence,
            "sources": list(sources_map.values()),
            "confidence": avg_conf,
            "conflicts": relevant_conflicts,
            "uncertainty_warnings": uncertainty_warnings,
            "uncertain": bool(uncertainty_warnings),
            "query_intent": query_intent,
            "answer_generation_method": generation_method,
        }
