"""Memory Resolution Engine deciding ADD, UPDATE, COEXIST, or FLAG."""

from __future__ import annotations

from typing import List, Optional

from backend.core.contradiction_detector import ComparisonResult
from backend.models.memory import (
    ConflictRelation,
    ExtractedFact,
    MemoryStatus,
    ResolutionAction,
    ResolutionDecision,
)
from backend.models.source import SourceRecord


class ResolutionEngine:
    """Selects deterministic, explainable memory actions without discarding history."""

    def resolve(
        self,
        new_fact: ExtractedFact,
        comparisons: List[ComparisonResult],
        confidence_score: float,
        new_source: Optional[SourceRecord] = None,
        conflict_review_threshold: float = 0.65,
    ) -> ResolutionDecision:
        if not comparisons:
            status = MemoryStatus.UNCERTAIN if new_fact.is_uncertain else (
                MemoryStatus.HISTORICAL if new_fact.is_historical else MemoryStatus.ACTIVE
            )
            return ResolutionDecision(
                action=ResolutionAction.ADD,
                reason="No conflicting or matching existing memory for this entity, attribute, and context.",
                affected_memory_ids=[],
                confidence=confidence_score,
                relation_detected=ConflictRelation.UNRELATED,
                mark_new_as_status=status,
            )

        # Priority 1: Contradictions -> FLAG
        contradictions = [c for c in comparisons if c.relation == ConflictRelation.CONTRADICTION]
        if contradictions:
            affected = [c.existing_memory.id for c in contradictions if c.existing_memory]
            reasons = "; ".join(c.reason for c in contradictions)
            return ResolutionDecision(
                action=ResolutionAction.FLAG,
                reason=f"Unresolved contradiction detected: {reasons}",
                affected_memory_ids=affected,
                confidence=min(confidence_score, conflict_review_threshold),
                relation_detected=ConflictRelation.CONTRADICTION,
                mark_new_as_status=MemoryStatus.DISPUTED,
                details={"conflict_type": "VALUE_CONTRADICTION"},
            )

        # Priority 2: Uncertain incoming claims conflicting with existing facts -> FLAG
        uncertains = [c for c in comparisons if c.relation == ConflictRelation.UNCERTAIN]
        if uncertains:
            affected = [c.existing_memory.id for c in uncertains if c.existing_memory]
            return ResolutionDecision(
                action=ResolutionAction.FLAG,
                reason="Incoming claim is hedged/uncertain and diverges from stored memory; flagged without overwriting active fact.",
                affected_memory_ids=affected,
                confidence=min(confidence_score, 0.55),
                relation_detected=ConflictRelation.UNCERTAIN,
                mark_new_as_status=MemoryStatus.UNCERTAIN,
                details={"conflict_type": "UNCERTAIN_CLAIM"},
            )

        # Priority 3: Explicit updates -> UPDATE (close previous validity, preserve history)
        updates = [c for c in comparisons if c.relation == ConflictRelation.UPDATE]
        if updates:
            affected = [c.existing_memory.id for c in updates if c.existing_memory]
            close_to = new_fact.valid_from or (new_source.source_timestamp if new_source else None)
            return ResolutionDecision(
                action=ResolutionAction.UPDATE,
                reason=updates[0].reason,
                affected_memory_ids=affected,
                confidence=confidence_score,
                relation_detected=ConflictRelation.UPDATE,
                close_previous_valid_to=close_to,
                mark_new_as_status=MemoryStatus.ACTIVE,
            )

        # Priority 4: Context differences or non-overlapping historical facts -> COEXIST
        context_diffs = [c for c in comparisons if c.relation == ConflictRelation.CONTEXT_DIFFERENCE]
        if context_diffs:
            affected = [c.existing_memory.id for c in context_diffs if c.existing_memory]
            new_status = MemoryStatus.HISTORICAL if new_fact.is_historical else MemoryStatus.ACTIVE
            return ResolutionDecision(
                action=ResolutionAction.COEXIST,
                reason=context_diffs[0].reason,
                affected_memory_ids=affected,
                confidence=confidence_score,
                relation_detected=ConflictRelation.CONTEXT_DIFFERENCE,
                mark_new_as_status=new_status,
            )

        # Priority 5: Exact duplicate -> COEXIST (corroborating evidence without duplicating active truth)
        same_facts = [c for c in comparisons if c.relation == ConflictRelation.SAME_FACT]
        if same_facts:
            affected = [c.existing_memory.id for c in same_facts if c.existing_memory]
            return ResolutionDecision(
                action=ResolutionAction.COEXIST,
                reason="Corroborates existing memory with additional source provenance.",
                affected_memory_ids=affected,
                confidence=min(0.99, confidence_score + 0.05),
                relation_detected=ConflictRelation.SAME_FACT,
                mark_new_as_status=MemoryStatus.ACTIVE,
                details={"is_duplicate_corroboration": True},
            )

        return ResolutionDecision(
            action=ResolutionAction.ADD,
            reason="New fact does not conflict with candidate memories.",
            affected_memory_ids=[],
            confidence=confidence_score,
            relation_detected=ConflictRelation.UNRELATED,
            mark_new_as_status=MemoryStatus.ACTIVE,
        )
