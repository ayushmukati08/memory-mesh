"""Rule-based confidence scoring from provenance, extraction, temporal, and conflict signals.

Note: Scores represent a deterministic heuristic combination of evidence signals in [0.0, 1.0],
not statistically calibrated probabilities.
"""

from __future__ import annotations

from typing import Dict, Tuple

from backend.core.temporal_engine import TemporalEngine
from backend.models.memory import ExtractedFact
from backend.models.source import SourceRecord


class ConfidenceManager:
    """Computes transparent heuristic confidence scores with component breakdowns."""

    @staticmethod
    def score_fact(
        fact: ExtractedFact,
        source: SourceRecord,
        entity_match_confidence: float = 1.0,
        confirmations: int = 0,
        has_conflict: bool = False,
    ) -> Tuple[float, Dict[str, float]]:
        source_rel = source.reliability_score
        extraction_cert = fact.extraction_confidence
        entity_cert = max(0.0, min(1.0, entity_match_confidence))

        # Temporal consistency signal
        temporal_sig = 0.85 if fact.valid_from else 0.72
        if fact.valid_from and fact.valid_to:
            cmp_res = TemporalEngine.compare_dates(fact.valid_from, fact.valid_to)
            if cmp_res is not None and cmp_res > 0:
                temporal_sig = 0.35

        # Weighted base heuristic
        base = (
            0.35 * source_rel
            + 0.30 * extraction_cert
            + 0.20 * entity_cert
            + 0.15 * temporal_sig
        )

        confirmation_boost = min(0.12, confirmations * 0.04)
        conflict_penalty = 0.28 if has_conflict else 0.0
        uncertainty_penalty = 0.22 if fact.is_uncertain else 0.0

        final_score = max(0.05, min(0.99, base + confirmation_boost - conflict_penalty - uncertainty_penalty))

        breakdown = {
            "source_reliability": round(source_rel, 3),
            "extraction_certainty": round(extraction_cert, 3),
            "entity_match_certainty": round(entity_cert, 3),
            "temporal_consistency": round(temporal_sig, 3),
            "confirmation_boost": round(confirmation_boost, 3),
            "conflict_penalty": round(conflict_penalty, 3),
            "uncertainty_penalty": round(uncertainty_penalty, 3),
        }
        return round(final_score, 3), breakdown
