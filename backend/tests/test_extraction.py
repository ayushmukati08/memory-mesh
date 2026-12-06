"""Tests for structured fact extraction, normalization, and validation."""

from __future__ import annotations

import json
import logging
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from pydantic import ValidationError

from backend.core.fact_extractor import FactExtractor
from backend.models.memory import ExtractedFact
from backend.providers.gemini_provider import GeminiProvider


def test_extract_simple_python_version():
    extractor = FactExtractor(GeminiProvider(api_key=""))
    res = extractor.extract("Server A uses Python 3.10.")
    assert len(res.facts) == 1
    fact = res.facts[0]
    assert fact.entity == "Server A"
    assert fact.attribute == "python_version"
    assert fact.value == "3.10"
    assert fact.is_explicit_update is False


def test_extract_migration_with_date():
    extractor = FactExtractor(GeminiProvider(api_key=""))
    res = extractor.extract("Server A migrated to Python 3.12 on March 1.", reference_date="2026-03-10")
    assert len(res.facts) == 1
    fact = res.facts[0]
    assert fact.entity == "Server A"
    assert fact.attribute == "python_version"
    assert fact.value == "3.12"
    assert fact.valid_from == "2026-03-01"
    assert fact.is_explicit_update is True


def test_extract_multiple_statements_and_context():
    extractor = FactExtractor(GeminiProvider(api_key=""))
    res = extractor.extract(
        "Rahul works at Google as a consultant.\nRahul works at Microsoft as a full-time employee."
    )
    assert len(res.facts) == 2
    assert res.facts[0].entity == "Rahul"
    assert res.facts[0].value == "Google"
    assert res.facts[0].context == "consultant"
    assert res.facts[1].entity == "Rahul"
    assert res.facts[1].value == "Microsoft"
    assert res.facts[1].context == "full_time"


def test_extract_uncertain_claim():
    extractor = FactExtractor(GeminiProvider(api_key=""))
    res = extractor.extract("Maybe Server A is deployed in Chennai.")
    assert len(res.facts) == 1
    assert res.facts[0].is_uncertain is True
    assert res.facts[0].extraction_confidence < 0.75


def test_extract_empty_input():
    extractor = FactExtractor(GeminiProvider(api_key=""))
    res = extractor.extract("   ")
    assert res.facts == []


def test_deterministic_strips_trailing_context_and_rejects_questions():
    extractor = FactExtractor(GeminiProvider(api_key=""))
    res = extractor.extract("Server A uses Python 3.12 in production.")
    assert len(res.facts) == 1
    assert res.facts[0].attribute == "python_version"
    assert res.facts[0].value == "3.12"
    assert res.facts[0].context == "production"

    q_res = extractor.extract("What Python version does Server A use?")
    assert q_res.facts == []

    gib_res = extractor.extract("???")
    assert gib_res.facts == []


def test_gemini_multi_fact_extraction_preserves_independent_contexts_and_unfamiliar_attrs():
    provider = GeminiProvider(api_key="", model="gemini-4-hydrogen")
    provider._client = MagicMock()
    provider._client.interactions.create.return_value = SimpleNamespace(
        output_text=json.dumps(
            {
                "facts": [
                    {
                        "entity": "CryoVault-9",
                        "entity_type": "equipment",
                        "attribute": "coolantPressureThreshold",
                        "value": "420 kPa",
                        "context": "production",
                    },
                    {
                        "entity": "CryoVault-9",
                        "entity_type": "equipment",
                        "attribute": "backup-vendor",
                        "value": "Helios",
                        "context": "staging",
                    },
                ]
            }
        )
    )

    extractor = FactExtractor(provider)
    res = extractor.extract(
        "CryoVault-9 coolant pressure threshold is 420 kPa in production. CryoVault-9 uses Helios as backup vendor in staging."
    )
    assert res.extraction_method == "gemini:gemini-4-hydrogen"
    assert len(res.facts) == 2
    assert res.facts[0].attribute == "coolant_pressure_threshold"
    assert res.facts[0].context == "production"
    assert res.facts[1].attribute == "backup_vendor"
    assert res.facts[1].context == "staging"


def test_malformed_gemini_extraction_and_api_failure_fall_back_safely(caplog):
    secret = "AIzaSecretExtractionKey12345"
    provider = GeminiProvider(api_key="", model="gemini-4-hydrogen")
    provider.api_key = secret
    provider._client = MagicMock()

    # 1. Malformed fields (empty entity / inverted dates) trigger retry & safe fallback
    provider._client.interactions.create.return_value = SimpleNamespace(
        output_text=json.dumps(
            {
                "facts": [
                    {
                        "entity": "   ",
                        "attribute": "---",
                        "value": "3.12",
                        "valid_from": "2026-05-01",
                        "valid_to": "2026-01-01",
                    }
                ]
            }
        )
    )
    extractor = FactExtractor(provider)
    res_bad = extractor.extract("Server A uses Python 3.12.")
    assert res_bad.extraction_method == "deterministic_fallback"
    assert len(res_bad.facts) == 1
    assert res_bad.facts[0].entity == "Server A"
    assert res_bad.facts[0].value == "3.12"

    # 2. API exception logs without leaking secret and uses deterministic_fallback
    provider._client.interactions.create.side_effect = RuntimeError(f"503 failure key={secret}")
    with caplog.at_level(logging.WARNING):
        res_err = extractor.extract("Server A uses Python 3.11.")
    assert res_err.extraction_method == "deterministic_fallback"
    assert res_err.facts[0].value == "3.11"
    assert secret not in caplog.text


def test_extracted_fact_rejects_inverted_validity_interval():
    with pytest.raises(ValidationError):
        ExtractedFact(
            entity="Server A",
            attribute="python_version",
            value="3.10",
            valid_from="2026-05-01",
            valid_to="2026-01-01",
        )
