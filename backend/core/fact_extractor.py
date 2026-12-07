"""Structured fact extraction and schema validation."""

from __future__ import annotations

from typing import Optional

from pydantic import ValidationError

from backend.core.temporal_engine import TemporalEngine
from backend.models.memory import ExtractedFact, ExtractionResult
from backend.providers.base import BaseReasoningProvider
from backend.providers.gemini_provider import (
    infer_context_from_text,
    normalize_attribute_name,
    normalize_relational_facts,
    normalize_snake_case,
)


class FactExtractor:
    """Extracts, normalizes, and validates structured facts from raw text."""

    def __init__(self, provider: BaseReasoningProvider) -> None:
        self.provider = provider

    def extract(self, text: str, reference_date: Optional[str] = None) -> ExtractionResult:
        if not text or not text.strip():
            return ExtractionResult(facts=[], extraction_method="none")

        raw_result = self.provider.extract_facts(text.strip(), reference_date=reference_date)
        validated_facts: list[ExtractedFact] = []

        ref_year = None
        if reference_date and len(reference_date) >= 4 and reference_date[:4].isdigit():
            ref_year = int(reference_date[:4])

        single_fact_mode = len(raw_result.facts) == 1
        for item in raw_result.facts:
            try:
                fact_dict = item.model_dump()
                norm_attr = normalize_attribute_name(fact_dict["attribute"])
                if not norm_attr:
                    continue
                fact_dict["attribute"] = norm_attr

                clause_text = fact_dict.get("raw_clause") or (text if single_fact_mode else "")
                if clause_text:
                    fact_dict["context"] = infer_context_from_text(
                        clause_text,
                        explicit_context=fact_dict.get("context"),
                        attribute=norm_attr,
                    )
                else:
                    fact_dict["context"] = normalize_snake_case(fact_dict.get("context")) or "general"

                if fact_dict.get("valid_from"):
                    fact_dict["valid_from"] = TemporalEngine.normalize_date_str(
                        fact_dict["valid_from"], default_year=ref_year
                    )
                if fact_dict.get("valid_to"):
                    fact_dict["valid_to"] = TemporalEngine.normalize_date_str(
                        fact_dict["valid_to"], default_year=ref_year
                    )
                validated = ExtractedFact.model_validate(fact_dict)
                validated_facts.append(validated)
            except (ValidationError, ValueError):
                continue

        validated_facts = normalize_relational_facts(validated_facts, source_text=text)
        return ExtractionResult(
            facts=validated_facts,
            extraction_method=raw_result.extraction_method,
        )
