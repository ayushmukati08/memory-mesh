"""Contradiction and relationship detection between a new fact and candidate memories."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import List, Optional

from backend.core.entity_resolver import normalize_entity_key
from backend.core.temporal_engine import TemporalEngine
from backend.models.memory import (
    ConflictRelation,
    ExtractedFact,
    MemoryRecord,
    MemoryStatus,
)
from backend.models.source import SourceRecord
from backend.providers.base import BaseReasoningProvider
from backend.providers.gemini_provider import normalize_attribute_name
from backend.storage.memory_repository import MemoryRepository


def normalize_value(val: str) -> str:
    return re.sub(r"\s+", " ", val.strip().lower())


def _is_negation_pair(val_a: str, val_b: str) -> bool:
    a, b = normalize_value(val_a), normalize_value(val_b)
    opposites = [
        ("active", "inactive"),
        ("online", "offline"),
        ("enabled", "disabled"),
        ("running", "stopped"),
        ("true", "false"),
        ("yes", "no"),
    ]
    for x, y in opposites:
        if (a == x and b == y) or (a == y and b == x):
            return True
    if a == f"not {b}" or b == f"not {a}":
        return True
    return False


_ISOLATED_SCOPED_CONTEXTS = frozenset(
    {"staging", "testing", "qa", "development", "consultant", "full_time", "part_time", "freelance"}
)


def _temporally_compatible_for_same_fact(mem: MemoryRecord, new_fact: ExtractedFact) -> bool:
    """Ensure duplicate consolidation never collapses historical records, updates, or distinct periods."""
    if new_fact.is_explicit_update:
        return False
    if mem.status == MemoryStatus.HISTORICAL:
        if not new_fact.is_historical:
            return False
        if mem.valid_from and new_fact.valid_from:
            cmp_vf = TemporalEngine.compare_dates(mem.valid_from, new_fact.valid_from)
            if cmp_vf is not None and cmp_vf != 0:
                return False
        elif bool(mem.valid_from) != bool(new_fact.valid_from):
            return False
        if mem.valid_to and new_fact.valid_to:
            cmp_vt = TemporalEngine.compare_dates(mem.valid_to, new_fact.valid_to)
            if cmp_vt is not None and cmp_vt != 0:
                return False
        elif bool(mem.valid_to) != bool(new_fact.valid_to):
            return False
        return True

    if new_fact.is_historical:
        return False
    if mem.valid_to and new_fact.valid_from:
        cmp_after = TemporalEngine.compare_dates(mem.valid_to, new_fact.valid_from)
        if cmp_after is not None and cmp_after <= 0:
            return False
    if new_fact.valid_to and mem.valid_from:
        cmp_before = TemporalEngine.compare_dates(new_fact.valid_to, mem.valid_from)
        if cmp_before is not None and cmp_before <= 0:
            return False
    return True


@dataclass
class ComparisonResult:
    existing_memory: Optional[MemoryRecord]
    relation: ConflictRelation
    reason: str
    can_coexist: bool = False


class ContradictionDetector:
    """Classifies relationship between a new fact and existing candidate memories."""

    def __init__(self, repo: MemoryRepository, provider: BaseReasoningProvider) -> None:
        self.repo = repo
        self.provider = provider

    def _entities_match(self, mem: MemoryRecord, new_fact: ExtractedFact) -> bool:
        """Verify candidate memory belongs to the same canonical entity (or registered alias)."""
        new_key = normalize_entity_key(new_fact.entity)
        if not new_key:
            return False
        if mem.entity_id:
            ent = self.repo.get_entity(mem.entity_id)
            if ent is not None:
                ent_keys = {normalize_entity_key(ent.canonical_name)}
                ent_keys.update(normalize_entity_key(a) for a in ent.aliases)
                return new_key in ent_keys
        if mem.entity_name:
            return normalize_entity_key(mem.entity_name) == new_key
        return True

    def compare_with_candidates(
        self,
        new_fact: ExtractedFact,
        candidates: List[MemoryRecord],
        new_source: Optional[SourceRecord] = None,
    ) -> List[ComparisonResult]:
        # Filter to same canonical entity & canonical attribute; exclude HISTORICAL unless evaluating
        # historical overlap, and exclude UNCERTAIN rumors unless incoming fact is uncertain/exact match.
        new_attr_canon = normalize_attribute_name(new_fact.attribute) or new_fact.attribute.lower()
        relevant = [
            m for m in candidates
            if self._entities_match(m, new_fact)
            and (normalize_attribute_name(m.attribute) or m.attribute.lower()) == new_attr_canon
            and m.status != MemoryStatus.HISTORICAL
            and (m.status != MemoryStatus.UNCERTAIN or new_fact.is_uncertain)
        ]
        # Also include historical memories when ingesting a historical statement
        if new_fact.is_historical:
            relevant = [
                m for m in candidates
                if self._entities_match(m, new_fact)
                and (normalize_attribute_name(m.attribute) or m.attribute.lower()) == new_attr_canon
                and (m.status != MemoryStatus.UNCERTAIN or new_fact.is_uncertain)
            ]

        if not relevant:
            return []

        results: List[ComparisonResult] = []
        new_val_norm = normalize_value(new_fact.value)
        new_ctx_norm = new_fact.context.strip().lower()

        for mem in relevant:
            mem_val_norm = normalize_value(mem.value)
            mem_ctx_norm = mem.context.strip().lower()

            # 1. Exact duplicate check (same value, compatible context, and compatible temporal state)
            same_or_general_ctx = mem_ctx_norm == new_ctx_norm or "general" in (mem_ctx_norm, new_ctx_norm)
            if (
                mem_val_norm == new_val_norm
                and same_or_general_ctx
                and _temporally_compatible_for_same_fact(mem, new_fact)
            ):
                if new_fact.is_negation:
                    results.append(
                        ComparisonResult(
                            existing_memory=mem,
                            relation=ConflictRelation.UPDATE if new_fact.valid_from else ConflictRelation.CONTRADICTION,
                            reason="New statement explicitly negates the existing fact.",
                        )
                    )
                    continue
                results.append(
                    ComparisonResult(
                        existing_memory=mem,
                        relation=ConflictRelation.SAME_FACT,
                        reason="New statement matches an existing active memory in a compatible context.",
                    )
                )
                continue

            # 2. Uncertain claim
            if new_fact.is_uncertain:
                results.append(
                    ComparisonResult(
                        existing_memory=mem,
                        relation=ConflictRelation.UNCERTAIN,
                        reason="Incoming statement contains hedging/uncertainty markers and differs from existing memory.",
                    )
                )
                continue

            # 3. Different explicit contexts (e.g., consultant vs full_time, production vs staging),
            # or an isolated scoped environment (staging/testing/qa/etc.) vs general default
            distinct_explicit = (
                mem_ctx_norm != new_ctx_norm
                and mem_ctx_norm != "general"
                and new_ctx_norm != "general"
            )
            isolated_vs_general = (
                mem_ctx_norm != new_ctx_norm
                and (
                    (mem_ctx_norm == "general" and new_ctx_norm in _ISOLATED_SCOPED_CONTEXTS)
                    or (new_ctx_norm == "general" and mem_ctx_norm in _ISOLATED_SCOPED_CONTEXTS)
                )
            )
            if distinct_explicit or isolated_vs_general:
                results.append(
                    ComparisonResult(
                        existing_memory=mem,
                        relation=ConflictRelation.CONTEXT_DIFFERENCE,
                        reason=f"Facts apply to distinct contexts ({mem.context} vs {new_fact.context}) and can coexist.",
                        can_coexist=True,
                    )
                )
                continue

            # 4. Historical new statement vs current active memory or distinct historical period
            if new_fact.is_historical:
                if mem.status == MemoryStatus.ACTIVE:
                    results.append(
                        ComparisonResult(
                            existing_memory=mem,
                            relation=ConflictRelation.CONTEXT_DIFFERENCE,
                            reason="New statement describes a past/historical state while existing memory is current.",
                            can_coexist=True,
                        )
                    )
                    continue
                if mem.status == MemoryStatus.HISTORICAL:
                    cmp_hist = TemporalEngine.compare_dates(mem.valid_from, new_fact.valid_from)
                    if (cmp_hist is not None and cmp_hist != 0) or (
                        mem_val_norm == new_val_norm and not new_fact.is_negation
                    ):
                        results.append(
                            ComparisonResult(
                                existing_memory=mem,
                                relation=ConflictRelation.CONTEXT_DIFFERENCE,
                                reason="Historical statements refer to distinct or compatible past validity periods and can coexist.",
                                can_coexist=True,
                            )
                        )
                        continue

            # 4b. Non-overlapping explicit temporal validity intervals can coexist
            if mem.valid_to and new_fact.valid_from:
                cmp_after = TemporalEngine.compare_dates(mem.valid_to, new_fact.valid_from)
                if cmp_after is not None and cmp_after <= 0:
                    results.append(
                        ComparisonResult(
                            existing_memory=mem,
                            relation=ConflictRelation.CONTEXT_DIFFERENCE,
                            reason="Validity periods do not overlap (new fact starts at or after existing fact ended).",
                            can_coexist=True,
                        )
                    )
                    continue
            if new_fact.valid_to and mem.valid_from:
                cmp_before = TemporalEngine.compare_dates(new_fact.valid_to, mem.valid_from)
                if cmp_before is not None and cmp_before <= 0:
                    results.append(
                        ComparisonResult(
                            existing_memory=mem,
                            relation=ConflictRelation.CONTEXT_DIFFERENCE,
                            reason="Validity periods do not overlap (new fact ended at or before existing fact began).",
                            can_coexist=True,
                        )
                    )
                    continue

            # 5. Explicit update / migration / replacement
            if new_fact.is_explicit_update:
                if new_fact.previous_value and normalize_value(new_fact.previous_value) == mem_val_norm:
                    results.append(
                        ComparisonResult(
                            existing_memory=mem,
                            relation=ConflictRelation.UPDATE,
                            reason="Explicit migration/update statement names the existing value as the prior state.",
                        )
                    )
                    continue

                # Check temporal ordering if dates exist
                cmp_res = TemporalEngine.compare_dates(mem.valid_from, new_fact.valid_from)
                if cmp_res is None or cmp_res <= 0:
                    results.append(
                        ComparisonResult(
                            existing_memory=mem,
                            relation=ConflictRelation.UPDATE,
                            reason="Explicit update/migration statement with compatible or later validity date.",
                        )
                    )
                    continue

            # 6. Direct negation pair (active vs inactive, etc.) without explicit update
            if _is_negation_pair(mem.value, new_fact.value) or new_fact.is_negation:
                results.append(
                    ComparisonResult(
                        existing_memory=mem,
                        relation=ConflictRelation.CONTRADICTION,
                        reason=f"Direct polarity contradiction between '{mem.value}' and '{new_fact.value}'.",
                    )
                )
                continue

            # 7. Incompatible different values in the same context without explicit update -> consult provider or flag
            existing_source = self.repo.get_source(mem.source_id)
            llm_check = self.provider.analyze_ambiguous_conflict(
                new_fact=new_fact,
                existing_memory=mem,
                existing_source=existing_source,
                new_source=new_source,
            )
            rel_str = str(llm_check.get("relation", "CONTRADICTION")).upper()
            try:
                rel_enum = ConflictRelation(rel_str)
            except ValueError:
                rel_enum = ConflictRelation.CONTRADICTION

            # Rule 3: Do not blindly accept UPDATE unless there is explicit update language or clear non-overlapping dates
            if rel_enum == ConflictRelation.UPDATE and not new_fact.is_explicit_update:
                cmp_res = TemporalEngine.compare_dates(mem.valid_from, new_fact.valid_from)
                if cmp_res is None:
                    rel_enum = ConflictRelation.CONTRADICTION

            results.append(
                ComparisonResult(
                    existing_memory=mem,
                    relation=rel_enum,
                    reason=str(llm_check.get("reason") or "Conflicting values detected in the same context."),
                    can_coexist=bool(llm_check.get("can_coexist", False)),
                )
            )

        # If a general fact already matches one specific active memory via SAME_FACT
        # (e.g. PostgreSQL general corroborating PostgreSQL production), do not flag
        # a separate explicit-context memory (e.g. SQLite staging) as a contradiction.
        if new_ctx_norm == "general" and any(r.relation == ConflictRelation.SAME_FACT for r in results):
            results = [
                ComparisonResult(
                    existing_memory=r.existing_memory,
                    relation=ConflictRelation.CONTEXT_DIFFERENCE,
                    reason=f"General claim already corroborated; distinct context ({r.existing_memory.context}) remains separate.",
                    can_coexist=True,
                )
                if (
                    r.relation == ConflictRelation.CONTRADICTION
                    and r.existing_memory is not None
                    and r.existing_memory.context.strip().lower() != "general"
                )
                else r
                for r in results
            ]

        return results
