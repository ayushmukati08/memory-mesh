"""Tests for Gemini-first structured query understanding and deterministic fallback."""

from __future__ import annotations

import json
import logging
from types import SimpleNamespace
from unittest.mock import MagicMock

from backend.models.memory import ExtractedFact
from backend.providers.gemini_provider import GeminiProvider


def _make_provider_with_mock_client(model: str = "gemini-4-hydrogen", api_key: str = "AIzaTestSecretKey1234567890"):
    provider = GeminiProvider(api_key="", model=model)
    provider.api_key = api_key
    mock_client = MagicMock()
    provider._client = mock_client
    return provider, mock_client


def test_gemini_always_called_even_when_deterministic_finds_entity():
    provider, mock_client = _make_provider_with_mock_client()
    mock_client.interactions.create.return_value = SimpleNamespace(
        output_text=json.dumps(
            {
                "entity": "Project Atlas",
                "attribute": "Cloud Provider",
                "time_reference": None,
                "context": None,
                "intent": "current",
            }
        )
    )

    question = "Which cloud provider does Project Atlas use?"
    # Verify deterministic alone misses attribute even though it finds entity
    det = provider._parse_query_deterministic(question)
    assert det["entity"] == "Project Atlas"
    assert det["attribute"] is None

    # Gemini-first parse_query must still call Gemini and return normalized snake_case attribute
    parsed = provider.parse_query(question)
    mock_client.interactions.create.assert_called_once()
    assert parsed == {
        "entity": "Project Atlas",
        "attribute": "cloud_provider",
        "time_reference": None,
        "context": None,
        "intent": "current",
        "parsing_source": "gemini:gemini-4-hydrogen",
    }


def test_gemini_query_database_and_camel_case_normalization():
    provider, mock_client = _make_provider_with_mock_client()
    mock_client.interactions.create.return_value = SimpleNamespace(
        output_text=json.dumps(
            {
                "entity": "Project Atlas",
                "attribute": "primaryDatabase",
                "time_reference": None,
                "context": "general",
                "intent": "current",
            }
        )
    )

    parsed = provider.parse_query("Which database does Project Atlas use?")
    assert parsed["entity"] == "Project Atlas"
    assert parsed["attribute"] == "primary_database"
    assert parsed["context"] is None
    assert parsed["intent"] == "current"
    assert parsed["parsing_source"] == "gemini:gemini-4-hydrogen"


def test_gemini_query_historical_deployment_with_time_reference():
    provider, mock_client = _make_provider_with_mock_client()
    mock_client.interactions.create.return_value = SimpleNamespace(
        output_text=json.dumps(
            {
                "entity": "Server A",
                "attribute": "deployment_region",
                "time_reference": "January 2025",
                "context": None,
                "intent": "historical",
            }
        )
    )

    parsed = provider.parse_query("Where was Server A deployed in January 2025?")
    assert parsed["entity"] == "Server A"
    assert parsed["attribute"] == "deployment_region"
    assert parsed["time_reference"] == "January 2025"
    assert parsed["intent"] == "historical"
    assert parsed["parsing_source"] == "gemini:gemini-4-hydrogen"


def test_gemini_query_rahul_previous_work():
    provider, mock_client = _make_provider_with_mock_client()
    mock_client.interactions.create.return_value = SimpleNamespace(
        output_text=json.dumps(
            {
                "entity": "Rahul",
                "attribute": "tools_used",
                "time_reference": None,
                "context": None,
                "intent": "historical",
            }
        )
    )

    parsed = provider.parse_query("What did Rahul work with previously?")
    assert parsed["entity"] == "Rahul"
    assert parsed["attribute"] == "tools_used"
    assert parsed["intent"] == "historical"
    assert parsed["parsing_source"] == "gemini:gemini-4-hydrogen"


def test_gemini_query_unfamiliar_entity_and_attribute():
    provider, mock_client = _make_provider_with_mock_client()
    mock_client.interactions.create.return_value = SimpleNamespace(
        output_text=json.dumps(
            {
                "entity": "CryoVault-9",
                "attribute": "Coolant Pressure Threshold",
                "time_reference": None,
                "context": "orbital-lab",
                "intent": "current",
            }
        )
    )

    parsed = provider.parse_query("What coolant pressure threshold does CryoVault-9 maintain in orbital-lab?")
    assert parsed["entity"] == "CryoVault-9"
    assert parsed["attribute"] == "coolant_pressure_threshold"
    assert parsed["context"] == "orbital_lab"
    assert parsed["intent"] == "current"
    assert parsed["parsing_source"] == "gemini:gemini-4-hydrogen"


def test_gemini_api_exception_falls_back_safely_without_leaking_key(caplog):
    secret = "AIzaSuperSecretKey987654321"
    provider, mock_client = _make_provider_with_mock_client(api_key=secret)
    mock_client.interactions.create.side_effect = RuntimeError(f"HTTP 500 with key={secret}")

    with caplog.at_level(logging.WARNING):
        parsed = provider.parse_query("What Python version does Server A currently use?")

    assert parsed["entity"] == "Server A"
    assert parsed["attribute"] == "python_version"
    assert parsed["intent"] == "current"
    assert parsed["parsing_source"] == "deterministic_fallback"
    assert secret not in caplog.text


def test_invalid_gemini_structured_output_triggers_fallback():
    provider, mock_client = _make_provider_with_mock_client()

    # Case 1: Malformed JSON
    mock_client.interactions.create.return_value = SimpleNamespace(output_text="{not valid json")
    parsed_bad_json = provider.parse_query("What Python version did Server A use in February?")
    assert parsed_bad_json["entity"] == "Server A"
    assert parsed_bad_json["intent"] == "historical"
    assert parsed_bad_json["parsing_source"] == "deterministic_fallback"

    # Case 2: Invalid intent value failing Pydantic validation
    mock_client.interactions.create.return_value = SimpleNamespace(
        output_text=json.dumps(
            {
                "entity": "Server A",
                "attribute": "python_version",
                "time_reference": None,
                "context": None,
                "intent": "unknown_intent_value",
            }
        )
    )
    parsed_bad_intent = provider.parse_query("What Python version does Server A currently use?")
    assert parsed_bad_intent["intent"] == "current"
    assert parsed_bad_intent["parsing_source"] == "deterministic_fallback"

    # Case 3: Empty output_text
    mock_client.interactions.create.return_value = SimpleNamespace(output_text="   ")
    parsed_empty = provider.parse_query("Where is Server B deployed?")
    assert parsed_empty["entity"] == "Server B"
    assert parsed_empty["parsing_source"] == "deterministic_fallback"


def test_retrieval_service_compatibility_with_gemini_parsed_query(services):
    ms = services["memory_service"]
    rs = services["retrieval_service"]
    provider = services["provider"]

    ms.ingest_structured_fact(
        ExtractedFact(
            entity="Project Atlas",
            entity_type="service",
            attribute="cloud_provider",
            value="AWS",
            context="production",
        )
    )

    mock_client = MagicMock()
    mock_client.interactions.create.return_value = SimpleNamespace(
        output_text=json.dumps(
            {
                "entity": "Project Atlas",
                "attribute": "cloud_provider",
                "time_reference": None,
                "context": None,
                "intent": "current",
            }
        )
    )
    provider._client = mock_client

    resp = rs.answer_question("Which cloud provider does Project Atlas use?")
    assert "AWS" in resp["answer"]
    assert resp["query_intent"]["entity"] == "Project Atlas"
    assert resp["query_intent"]["attribute"] == "cloud_provider"
    assert resp["query_intent"]["parsing_source"].startswith("gemini:")


def test_deterministic_historical_database_and_cloud_region_parsing():
    provider = GeminiProvider(api_key="", model="gemini-3.6-flash")

    for q in (
        "Which database did Project Atlas use previously?",
        "What databases did Project Atlas use in the past?",
        "What database did Project Atlas use earlier?",
    ):
        parsed = provider.parse_query(q)
        assert parsed["entity"] == "Project Atlas"
        assert parsed["attribute"] == "database"
        assert parsed["intent"] == "historical"
        assert parsed["parsing_source"] == "deterministic_fallback"

    for q in (
        "What cloud region does Project Atlas use?",
        "Which cloud region is Project Atlas deployed in?",
    ):
        parsed = provider.parse_query(q)
        assert parsed["entity"] == "Project Atlas"
        assert parsed["attribute"] == "cloud_region"
        assert parsed["intent"] == "current"
        assert parsed["parsing_source"] == "deterministic_fallback"


def test_programming_language_canonicalization_gemini_and_deterministic():
    from backend.providers.gemini_provider import normalize_attribute_name

    for variant in (
        "programming_language",
        "primary_programming_language",
        "primary language",
        "main programming language",
    ):
        assert normalize_attribute_name(variant) == "primary_programming_language"

    # Deterministic parsing matches Gemini canonical output
    det_provider = GeminiProvider(api_key="", model="gemini-3.5-flash-lite")
    for q in (
        "Which programming language does Project Atlas use?",
        "What is Project Atlas's primary language?",
        "What is Project Atlas's main programming language?",
    ):
        det_parsed = det_provider.parse_query(q)
        assert det_parsed["entity"] == "Project Atlas"
        assert det_parsed["attribute"] == "primary_programming_language"
        assert det_parsed["parsing_source"] == "deterministic_fallback"

    # Gemini parsing canonicalizes any returned variant to primary_programming_language
    gem_provider, mock_client = _make_provider_with_mock_client(model="gemini-3.5-flash-lite")
    for returned_attr in ("programming_language", "primary language", "main programming language"):
        mock_client.interactions.create.return_value = SimpleNamespace(
            output_text=json.dumps(
                {
                    "entity": "Project Atlas",
                    "attribute": returned_attr,
                    "time_reference": None,
                    "context": None,
                    "intent": "current",
                }
            )
        )
        gem_parsed = gem_provider.parse_query("Which programming language does Project Atlas use?")
        assert gem_parsed["attribute"] == "primary_programming_language"
        assert gem_parsed["parsing_source"] == "gemini:gemini-3.5-flash-lite"


def test_historical_role_attribute_normalization_and_retrieval(services):
    from backend.models.conflict import ConflictResolutionRequest
    from backend.providers.gemini_provider import normalize_query_attribute

    for raw in ("original_lead", "initial_lead", "former_lead", "previous_project_lead", "past_lead"):
        assert normalize_query_attribute(raw) == "project_lead"
    # Non-temporal protected / unrelated names stay distinct
    assert normalize_query_attribute("original_content") == "original_content"
    assert normalize_query_attribute("first_name") == "first_name"

    ms = services["memory_service"]
    rs = services["retrieval_service"]
    repo = services["repo"]
    provider = services["provider"]

    r_old = ms.ingest_text("Jordan Patel is the project lead of Initiative Vega.", observed_at="2026-01-01T00:00:00Z")
    ms.ingest_text("Nadia Kim is the project lead of Initiative Vega.", observed_at="2026-02-01T00:00:00Z")
    conflicts = repo.list_conflicts()
    assert len(conflicts) == 1
    ms.resolve_conflict(conflicts[0].id, ConflictResolutionRequest(resolution="keep_b", explanation="Handover"))

    # Mock Gemini returning attribute="original_lead" (Defect 1 exact reproduction shape)
    mock_client = MagicMock()
    mock_client.interactions.create.side_effect = [
        SimpleNamespace(
            output_text=json.dumps(
                {
                    "entity": "Initiative Vega",
                    "attribute": "original_lead",
                    "time_reference": None,
                    "context": None,
                    "intent": "historical",
                }
            )
        ),
        SimpleNamespace(
            output_text=json.dumps(
                {
                    "answer": "Jordan Patel was the original lead of Initiative Vega.",
                    "answerable": True,
                    "evidence_memory_ids": [r_old["memory_id"]],
                    "reasoning_summary": "Historical project_lead record.",
                }
            )
        ),
        SimpleNamespace(
            output_text=json.dumps({"answer": "Jordan Patel was the original lead of Initiative Vega."})
        ),
    ]
    provider._client = mock_client

    resp = rs.answer_question("Who was the original lead of Initiative Vega?")
    assert resp["answerable"] is True
    assert resp["query_intent"]["attribute"] == "project_lead"
    assert resp["query_intent"]["intent"] == "historical"
    assert resp["evidence_memory_ids"] == [r_old["memory_id"]]
    assert "Jordan Patel" in resp["answer"]


def test_current_time_reference_never_flips_intent_to_historical(services):
    ms = services["memory_service"]
    rs = services["retrieval_service"]
    provider = services["provider"]

    r1 = ms.ingest_text("Maya Chen leads Platform Borealis.", observed_at="2026-01-15T00:00:00Z")

    for cur_ref in ("current", "now", "present", "today"):
        mock_client = MagicMock()
        mock_client.interactions.create.side_effect = [
            SimpleNamespace(
                output_text=json.dumps(
                    {
                        "entity": "Platform Borealis",
                        "attribute": "project_lead",
                        "time_reference": cur_ref,
                        "context": None,
                        "intent": "current",
                    }
                )
            ),
            SimpleNamespace(
                output_text=json.dumps(
                    {
                        "answer": "Maya Chen is currently leading Platform Borealis.",
                        "answerable": True,
                        "evidence_memory_ids": [r1["memory_id"]],
                        "reasoning_summary": "Active lead record.",
                    }
                )
            ),
            SimpleNamespace(
                output_text=json.dumps({"answer": "Maya Chen is currently leading Platform Borealis."})
            ),
        ]
        provider._client = mock_client

        resp = rs.answer_question("Who is currently leading Platform Borealis?")
        assert resp["answerable"] is True
        assert resp["query_intent"]["intent"] == "current"
        assert resp["query_intent"]["time_reference"] is None
        assert resp["evidence_memory_ids"] == [r1["memory_id"]]
        assert "Maya Chen" in resp["answer"]


def test_possessive_team_subunit_scope_alignment_and_strict_entity_isolation(services):
    ms = services["memory_service"]
    rs = services["retrieval_service"]
    repo = services["repo"]
    provider = services["provider"]

    r_proj = ms.ingest_text("Jordan Patel is the lead of Initiative Vega.")
    r_team = ms.ingest_text("Maya Chen also leads Initiative Vega's security team.")
    assert len(repo.list_conflicts()) == 0
    assert r_proj["entity_name"] == "Initiative Vega"
    assert r_team["entity_name"] == "Initiative Vega's security team"
    assert r_team["extracted_facts"][0]["attribute"] == "team_lead"

    # 1. Deterministic query for sub-unit team resolves strictly to Initiative Vega's security team
    det_team = rs.answer_question("Who leads Initiative Vega's security team?")
    assert det_team["answerable"] is True
    assert det_team["query_intent"]["entity"] == "Initiative Vega's security team"
    assert det_team["query_intent"]["attribute"] == "team_lead"
    assert det_team["evidence_memory_ids"] == [r_team["memory_id"]]
    assert "Maya Chen" in det_team["answer"]

    # 2. Deterministic query for parent project resolves strictly to Initiative Vega (not security team)
    det_proj = rs.answer_question("Who is currently leading Initiative Vega?")
    assert det_proj["answerable"] is True
    assert det_proj["evidence_memory_ids"] == [r_proj["memory_id"]]
    assert "Jordan Patel" in det_proj["answer"]
    assert "Maya Chen" not in det_proj["answer"]

    # 3. Mocked Gemini splitting entity="Initiative Vega", attribute="security_team_lead", context="security_team"
    #    is aligned cleanly to the canonical sub-unit representation without weakening entity validation
    mock_client = MagicMock()
    mock_client.interactions.create.side_effect = [
        SimpleNamespace(
            output_text=json.dumps(
                {
                    "entity": "Initiative Vega",
                    "attribute": "security_team_lead",
                    "time_reference": None,
                    "context": "security_team",
                    "intent": "current",
                }
            )
        ),
        SimpleNamespace(
            output_text=json.dumps(
                {
                    "answer": "Maya Chen leads Initiative Vega's security team.",
                    "answerable": True,
                    "evidence_memory_ids": [r_team["memory_id"]],
                    "reasoning_summary": "Direct match for team_lead on Initiative Vega's security team.",
                }
            )
        ),
        SimpleNamespace(
            output_text=json.dumps({"answer": "Maya Chen leads Initiative Vega's security team."})
        ),
    ]
    provider._client = mock_client

    gem_team = rs.answer_question("Who leads Initiative Vega's security team?")
    assert gem_team["answerable"] is True
    assert gem_team["query_intent"]["entity"] == "Initiative Vega's security team"
    assert gem_team["query_intent"]["attribute"] == "team_lead"
    assert gem_team["query_intent"]["context"] is None
    assert gem_team["evidence_memory_ids"] == [r_team["memory_id"]]
    assert "Maya Chen" in gem_team["answer"]

    # 4. Unknown attribute still strictly abstains
    provider._client = None
    abstain = rs.answer_question("What cloud region does Initiative Vega use?")
    assert abstain["answerable"] is False
    assert abstain["evidence_memory_ids"] == []

