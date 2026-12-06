"""Tests for structured Gemini answerability, Python evidence validation, and deterministic fallback."""

from __future__ import annotations

import json
from types import SimpleNamespace
from unittest.mock import MagicMock

from backend.core.answer_generator import AnswerGenerator
from backend.models.memory import ExtractedFact
from backend.providers.gemini_provider import GeminiProvider


def _mock_gemini_client_for_query_and_answer(
    parse_payload: dict,
    answer_payload: dict,
    final_answer_payload: dict | None = None,
) -> MagicMock:
    client = MagicMock()
    responses = [
        SimpleNamespace(output_text=json.dumps(parse_payload)),
        SimpleNamespace(output_text=json.dumps(answer_payload)),
    ]
    if final_answer_payload is not None:
        responses.append(SimpleNamespace(output_text=json.dumps(final_answer_payload)))
    client.interactions.create.side_effect = responses
    return client


def test_supported_database_question_with_valid_evidence(services):
    ms = services["memory_service"]
    rs = services["retrieval_service"]
    provider = services["provider"]

    res = ms.ingest_structured_fact(
        ExtractedFact(entity="Project Atlas", entity_type="service", attribute="database", value="PostgreSQL"),
        source_type="deployment_report",
        source_name="Atlas Spec",
    )
    db_mem_id = res["memory_id"]

    provider._client = _mock_gemini_client_for_query_and_answer(
        parse_payload={
            "entity": "Project Atlas",
            "attribute": "database",
            "time_reference": None,
            "context": None,
            "intent": "current",
        },
        answer_payload={
            "answer": "Project Atlas currently uses PostgreSQL.",
            "answerable": True,
            "evidence_memory_ids": [db_mem_id],
            "reasoning_summary": "The retrieved database memory for Project Atlas directly states PostgreSQL.",
        },
        final_answer_payload={
            "answer": "Project Atlas currently uses PostgreSQL.",
        },
    )

    resp = rs.answer_question("Which database does Project Atlas use?")
    assert resp["answerable"] is True
    assert "PostgreSQL" in resp["answer"]
    assert resp["evidence_memory_ids"] == [db_mem_id]
    assert len(resp["memories_used"]) == 1
    assert resp["memories_used"][0]["id"] == db_mem_id
    assert len(resp["sources"]) == 1
    assert resp["confidence"] > 0.0
    assert resp["uncertain"] is False
    assert resp["answer_generation_method"] == f"gemini:{provider.model}"


def test_unrelated_attributes_on_same_entity_return_insufficient_evidence(services):
    ms = services["memory_service"]
    rs = services["retrieval_service"]
    provider = services["provider"]

    r_py = ms.ingest_structured_fact(
        ExtractedFact(entity="Project Atlas", entity_type="service", attribute="python_version", value="3.12"),
    )
    r_db = ms.ingest_structured_fact(
        ExtractedFact(entity="Project Atlas", entity_type="service", attribute="database", value="PostgreSQL"),
    )

    # Even if Gemini mistakenly claims answerable=true using python_version/database IDs for cloud_provider,
    # Python programmatic validation must reject the ineligible attributes.
    provider._client = _mock_gemini_client_for_query_and_answer(
        parse_payload={
            "entity": "Project Atlas",
            "attribute": "cloud_provider",
            "time_reference": None,
            "context": None,
            "intent": "current",
        },
        answer_payload={
            "answer": "Project Atlas uses PostgreSQL and Python 3.12.",
            "answerable": True,
            "evidence_memory_ids": [r_py["memory_id"], r_db["memory_id"]],
            "reasoning_summary": "Same entity memories found.",
        },
    )

    resp = rs.answer_question("Which cloud provider does Project Atlas use?")
    assert resp["answerable"] is False
    assert resp["uncertain"] is True
    assert resp["confidence"] == 0.0
    assert resp["evidence_memory_ids"] == []
    assert resp["memories_used"] == []
    assert "insufficient evidence" in resp["answer"].lower()
    assert len(resp["rejected_evidence"]) == 2


def test_reject_fabricated_unretrieved_evidence_id():
    provider = GeminiProvider(api_key="", model="gemini-4-hydrogen")
    provider._client = MagicMock()
    provider._client.interactions.create.return_value = SimpleNamespace(
        output_text=json.dumps(
            {
                "answer": "Project Atlas uses AWS.",
                "answerable": True,
                "evidence_memory_ids": ["fabricated-id-999"],
                "reasoning_summary": "Fabricated citation.",
            }
        )
    )

    generator = AnswerGenerator(provider)
    retrieved = [
        {
            "id": "real-mem-1",
            "entity_id": "ent-1",
            "entity_name": "Project Atlas",
            "attribute": "cloud_provider",
            "value": "GCP",
            "context": "general",
            "status": "ACTIVE",
            "confidence_score": 0.9,
            "source_id": "src-1",
        }
    ]
    resp = generator.generate(
        question="Which cloud provider does Project Atlas use?",
        memories=retrieved,
        conflicts=[],
        query_intent={"entity": "Project Atlas", "attribute": "cloud_provider", "intent": "current"},
    )
    assert resp["answerable"] is False
    assert resp["uncertain"] is True
    assert resp["confidence"] == 0.0
    assert resp["evidence_memory_ids"] == []
    assert resp["memories_used"] == []
    assert resp["rejected_evidence"] == [{"memory_id": "fabricated-id-999", "reason": "not_in_retrieved_memories"}]


def test_reject_answerable_true_with_empty_evidence_ids():
    provider = GeminiProvider(api_key="", model="gemini-4-hydrogen")
    provider._client = MagicMock()
    provider._client.interactions.create.return_value = SimpleNamespace(
        output_text=json.dumps(
            {
                "answer": "Project Atlas uses Azure.",
                "answerable": True,
                "evidence_memory_ids": [],
                "reasoning_summary": "No IDs supplied.",
            }
        )
    )

    generator = AnswerGenerator(provider)
    retrieved = [
        {
            "id": "real-mem-1",
            "entity_id": "ent-1",
            "entity_name": "Project Atlas",
            "attribute": "database",
            "value": "PostgreSQL",
            "context": "general",
            "status": "ACTIVE",
            "confidence_score": 0.9,
            "source_id": "src-1",
        }
    ]
    resp = generator.generate(
        question="Which cloud provider does Project Atlas use?",
        memories=retrieved,
        conflicts=[],
        query_intent={"entity": "Project Atlas", "attribute": "cloud_provider", "intent": "current"},
    )
    assert resp["answerable"] is False
    assert resp["uncertain"] is True
    assert resp["confidence"] == 0.0
    assert resp["evidence_memory_ids"] == []
    assert "insufficient evidence" in resp["answer"].lower()


def test_gemini_answerable_false_abstains_despite_unrelated_memories():
    provider = GeminiProvider(api_key="", model="gemini-4-hydrogen")
    provider._client = MagicMock()
    provider._client.interactions.create.return_value = SimpleNamespace(
        output_text=json.dumps(
            {
                "answer": "Insufficient evidence for cloud provider.",
                "answerable": False,
                "evidence_memory_ids": [],
                "reasoning_summary": "Only database and Python version memories were provided.",
            }
        )
    )

    generator = AnswerGenerator(provider)
    retrieved = [
        {
            "id": "mem-db",
            "entity_id": "ent-1",
            "entity_name": "Project Atlas",
            "attribute": "database",
            "value": "PostgreSQL",
            "context": "general",
            "status": "ACTIVE",
            "confidence_score": 0.92,
            "source_id": "src-1",
        }
    ]
    resp = generator.generate(
        question="Which cloud provider does Project Atlas use?",
        memories=retrieved,
        conflicts=[],
        query_intent={"entity": "Project Atlas", "attribute": "cloud_provider", "intent": "current"},
    )
    assert resp["answerable"] is False
    assert resp["uncertain"] is True
    assert resp["confidence"] == 0.0
    assert resp["memories_used"] == []
    assert resp["sources"] == []
    assert "Only database and Python version memories were provided." in resp["answer"]


def test_disputed_memory_preserves_conflict_warnings(services):
    ms = services["memory_service"]
    rs = services["retrieval_service"]
    provider = services["provider"]

    r1 = ms.ingest_text("Server B is deployed in Mumbai.")
    r2 = ms.ingest_text("Server B is deployed in Delhi.")

    provider._client = _mock_gemini_client_for_query_and_answer(
        parse_payload={
            "entity": "Server B",
            "attribute": "deployment_region",
            "time_reference": None,
            "context": None,
            "intent": "current",
        },
        answer_payload={
            "answer": "Server B deployment region is disputed between Mumbai and Delhi.",
            "answerable": True,
            "evidence_memory_ids": [r1["memory_id"], r2["memory_id"]],
            "reasoning_summary": "Two conflicting active/disputed deployment_region memories exist.",
        },
        final_answer_payload={
            "answer": "Server B deployment region is disputed between Mumbai and Delhi.",
        },
    )

    resp = rs.answer_question("Where is Server B deployed?")
    assert resp["answerable"] is True
    assert len(resp["conflicts"]) == 1
    assert resp["uncertain"] is True
    assert resp["confidence"] <= 0.55
    assert any("conflict" in w.lower() for w in resp["uncertainty_warnings"])
    assert any("disputed" in w.lower() for w in resp["uncertainty_warnings"])


def test_historical_query_rejects_ineligible_current_record():
    provider = GeminiProvider(api_key="", model="gemini-4-hydrogen")
    provider._client = MagicMock()
    provider._client.interactions.create.return_value = SimpleNamespace(
        output_text=json.dumps(
            {
                "answer": "Server A used Python 3.12.",
                "answerable": True,
                "evidence_memory_ids": ["mem-current-312"],
                "reasoning_summary": "Selected active record.",
            }
        )
    )

    generator = AnswerGenerator(provider)
    current_only = [
        {
            "id": "mem-current-312",
            "entity_id": "ent-1",
            "entity_name": "Server A",
            "attribute": "python_version",
            "value": "3.12",
            "context": "general",
            "valid_from": "2026-03-01",
            "valid_to": None,
            "status": "ACTIVE",
            "confidence_score": 0.9,
            "source_id": "src-2",
        }
    ]

    resp = generator.generate(
        question="What Python version did Server A use in February?",
        memories=current_only,
        conflicts=[],
        query_intent={
            "entity": "Server A",
            "attribute": "python_version",
            "time_reference": "February",
            "intent": "historical",
        },
    )
    assert resp["answerable"] is False
    assert resp["uncertain"] is True
    assert resp["confidence"] == 0.0
    assert resp["evidence_memory_ids"] == []
    assert resp["rejected_evidence"][0]["reason"].startswith("outside_requested_time_range")


def test_gemini_api_failure_uses_deterministic_fallback_and_reports_method(services):
    ms = services["memory_service"]
    rs = services["retrieval_service"]
    provider = services["provider"]

    ms.ingest_structured_fact(
        ExtractedFact(entity="Project Atlas", entity_type="service", attribute="database", value="PostgreSQL"),
        source_type="deployment_report",
        source_name="Atlas Spec",
    )

    mock_client = MagicMock()
    mock_client.interactions.create.side_effect = RuntimeError("Upstream 503 error")
    provider._client = mock_client

    resp = rs.answer_question("Which database does Project Atlas use?")
    assert resp["answerable"] is True
    assert "PostgreSQL" in resp["answer"]
    assert resp["answer_generation_method"] == "deterministic_fallback"
    assert resp["query_intent"]["parsing_source"] == "deterministic_fallback"


def test_cloud_provider_rejects_partial_provider_attribute():
    provider = GeminiProvider(api_key="", model="gemini-4-hydrogen")
    provider._client = MagicMock()
    provider._client.interactions.create.return_value = SimpleNamespace(
        output_text=json.dumps(
            {
                "answer": "Project Atlas uses FastNet.",
                "answerable": True,
                "evidence_memory_ids": ["mem-provider-only"],
                "reasoning_summary": "Matched provider attribute.",
            }
        )
    )

    generator = AnswerGenerator(provider)
    retrieved = [
        {
            "id": "mem-provider-only",
            "entity_id": "ent-1",
            "entity_name": "Project Atlas",
            "attribute": "provider",
            "value": "FastNet",
            "context": "general",
            "status": "ACTIVE",
            "confidence_score": 0.9,
            "source_id": "src-1",
        }
    ]
    resp = generator.generate(
        question="Which cloud provider does Project Atlas use?",
        memories=retrieved,
        conflicts=[],
        query_intent={"entity": "Project Atlas", "attribute": "cloud_provider", "intent": "current"},
    )
    assert resp["answerable"] is False
    assert resp["uncertain"] is True
    assert resp["confidence"] == 0.0
    assert resp["evidence_memory_ids"] == []
    assert resp["rejected_evidence"] == [{"memory_id": "mem-provider-only", "reason": "attribute_mismatch:provider"}]


def test_similar_but_different_entity_rejected_even_with_entity_match_signal():
    provider = GeminiProvider(api_key="", model="gemini-4-hydrogen")
    provider._client = MagicMock()
    provider._client.interactions.create.return_value = SimpleNamespace(
        output_text=json.dumps(
            {
                "answer": "Project Atlas uses GCP.",
                "answerable": True,
                "evidence_memory_ids": ["mem-legacy"],
                "reasoning_summary": "Matched Project Atlas Legacy.",
            }
        )
    )

    generator = AnswerGenerator(provider)
    retrieved = [
        {
            "id": "mem-legacy",
            "entity_id": "ent-legacy",
            "entity_name": "Project Atlas Legacy",
            "attribute": "cloud_provider",
            "value": "GCP",
            "context": "general",
            "status": "ACTIVE",
            "confidence_score": 0.9,
            "source_id": "src-1",
            "match_signals": ["entity_match"],
        }
    ]
    resp = generator.generate(
        question="Which cloud provider does Project Atlas use?",
        memories=retrieved,
        conflicts=[],
        query_intent={"entity": "Project Atlas", "attribute": "cloud_provider", "intent": "current"},
    )
    assert resp["answerable"] is False
    assert resp["uncertain"] is True
    assert resp["confidence"] == 0.0
    assert resp["evidence_memory_ids"] == []
    assert resp["rejected_evidence"] == [
        {"memory_id": "mem-legacy", "reason": "entity_mismatch:Project Atlas Legacy"}
    ]


def test_query_with_entity_rejects_memory_missing_entity_identity():
    provider = GeminiProvider(api_key="", model="gemini-4-hydrogen")
    provider._client = MagicMock()
    provider._client.interactions.create.return_value = SimpleNamespace(
        output_text=json.dumps(
            {
                "answer": "It uses AWS.",
                "answerable": True,
                "evidence_memory_ids": ["mem-no-entity"],
                "reasoning_summary": "Used memory without entity_name.",
            }
        )
    )

    generator = AnswerGenerator(provider)
    retrieved = [
        {
            "id": "mem-no-entity",
            "entity_id": "",
            "entity_name": None,
            "attribute": "cloud_provider",
            "value": "AWS",
            "context": "general",
            "status": "ACTIVE",
            "confidence_score": 0.9,
            "source_id": "src-1",
        }
    ]
    resp = generator.generate(
        question="Which cloud provider does Project Atlas use?",
        memories=retrieved,
        conflicts=[],
        query_intent={"entity": "Project Atlas", "attribute": "cloud_provider", "intent": "current"},
    )
    assert resp["answerable"] is False
    assert resp["confidence"] == 0.0
    assert resp["rejected_evidence"] == [{"memory_id": "mem-no-entity", "reason": "missing_entity_identity"}]


def test_generic_description_record_cannot_support_specific_attribute():
    provider = GeminiProvider(api_key="")  # deterministic fallback
    generator = AnswerGenerator(provider)
    retrieved = [
        {
            "id": "mem-desc",
            "entity_id": "ent-1",
            "entity_name": "Project Atlas",
            "attribute": "description",
            "value": "Project Atlas is an internal analytics service",
            "context": "general",
            "status": "ACTIVE",
            "confidence_score": 0.85,
            "source_id": "src-1",
        }
    ]
    resp = generator.generate(
        question="Which cloud provider does Project Atlas use?",
        memories=retrieved,
        conflicts=[],
        query_intent={"entity": "Project Atlas", "attribute": "cloud_provider", "intent": "current"},
    )
    assert resp["answerable"] is False
    assert resp["uncertain"] is True
    assert resp["confidence"] == 0.0
    assert resp["memories_used"] == []
    assert resp["answer_generation_method"] == "deterministic_fallback"


def test_deterministic_fallback_excludes_unrelated_memories_and_uses_only_eligible():
    provider = GeminiProvider(api_key="")
    generator = AnswerGenerator(provider)
    retrieved = [
        {
            "id": "mem-py",
            "entity_id": "ent-1",
            "entity_name": "Project Atlas",
            "attribute": "python_version",
            "value": "3.12",
            "context": "production",
            "status": "ACTIVE",
            "confidence_score": 0.9,
            "source_id": "src-py",
            "source_name": "Py Spec",
        },
        {
            "id": "mem-cloud",
            "entity_id": "ent-1",
            "entity_name": "Project Atlas",
            "attribute": "cloud_provider",
            "value": "AWS",
            "context": "production",
            "status": "ACTIVE",
            "confidence_score": 0.92,
            "source_id": "src-cloud",
            "source_name": "Cloud Spec",
        },
    ]
    resp = generator.generate(
        question="Which cloud provider does Project Atlas use?",
        memories=retrieved,
        conflicts=[],
        query_intent={"entity": "Project Atlas", "attribute": "cloud_provider", "intent": "current"},
    )
    assert resp["answerable"] is True
    assert resp["answer_generation_method"] == "deterministic_fallback"
    assert resp["evidence_memory_ids"] == ["mem-cloud"]
    assert [m["id"] for m in resp["memories_used"]] == ["mem-cloud"]
    assert [s["source_id"] for s in resp["sources"]] == ["src-cloud"]
    assert "AWS" in resp["answer"]
    assert "3.12" not in resp["answer"]


def test_deterministic_fallback_returns_insufficient_evidence_when_no_records_qualify():
    provider = GeminiProvider(api_key="")
    retrieved = [
        {
            "id": "mem-py",
            "entity_id": "ent-1",
            "entity_name": "Project Atlas",
            "attribute": "python_version",
            "value": "3.12",
            "context": "production",
            "status": "ACTIVE",
            "confidence_score": 0.9,
            "source_id": "src-py",
        },
        {
            "id": "mem-db",
            "entity_id": "ent-1",
            "entity_name": "Project Atlas",
            "attribute": "database",
            "value": "PostgreSQL",
            "context": "production",
            "status": "ACTIVE",
            "confidence_score": 0.9,
            "source_id": "src-db",
        },
    ]
    # Direct call to provider.generate_structured_answer must already abstain before fallback synthesis
    direct = provider.generate_structured_answer(
        question="Which cloud provider does Project Atlas use?",
        memories=retrieved,
        conflicts=[],
        query_intent={"entity": "Project Atlas", "attribute": "cloud_provider", "intent": "current"},
    )
    assert direct["answerable"] is False
    assert direct["evidence_memory_ids"] == []
    assert direct["generation_method"] == "deterministic_fallback"
    assert "insufficient evidence" in direct["answer"].lower()

    generator = AnswerGenerator(provider)
    resp = generator.generate(
        question="Which cloud provider does Project Atlas use?",
        memories=retrieved,
        conflicts=[],
        query_intent={"entity": "Project Atlas", "attribute": "cloud_provider", "intent": "current"},
    )
    assert resp["answerable"] is False
    assert resp["evidence_memory_ids"] == []
    assert resp["memories_used"] == []
    assert resp["sources"] == []
    assert resp["confidence"] == 0.0
    assert resp["uncertain"] is True
    assert resp["answer_generation_method"] == "deterministic_fallback"


def test_entity_alias_resolved_via_entity_resolver_still_qualifies(services):
    ms = services["memory_service"]
    repo = services["repo"]
    er = services["entity_resolver"]
    provider = services["provider"]

    res = ms.ingest_structured_fact(
        ExtractedFact(entity="Server A", entity_type="server", attribute="python_version", value="3.12"),
        source_type="deployment_report",
        source_name="Server Spec",
    )
    repo.update_entity_aliases(res["entity_id"], ["Primary Compute Node"])

    generator = AnswerGenerator(provider, entity_resolver=er)
    mem_dict = repo.get_memory(res["memory_id"]).model_dump()
    resp = generator.generate(
        question="What Python version does Primary Compute Node use?",
        memories=[mem_dict],
        conflicts=[],
        query_intent={"entity": "Primary Compute Node", "attribute": "python_version", "intent": "current"},
    )
    assert resp["answerable"] is True
    assert resp["evidence_memory_ids"] == [res["memory_id"]]
    assert "3.12" in resp["answer"]


def test_mixed_valid_and_rejected_evidence_regenerates_without_rejected_claims():
    provider = GeminiProvider(api_key="", model="gemini-4-hydrogen")
    provider._client = MagicMock()
    # Stage 1 proposes one valid (mem-db) and one invalid (mem-py) ID and mixes both into its initial answer.
    # Stage 2 receives ONLY mem-db and produces the grounded final answer.
    provider._client.interactions.create.side_effect = [
        SimpleNamespace(
            output_text=json.dumps(
                {
                    "answer": "Project Atlas uses PostgreSQL and Python 3.12.",
                    "answerable": True,
                    "evidence_memory_ids": ["mem-db", "mem-py", "fabricated-999"],
                    "reasoning_summary": "Proposed database and other records.",
                }
            )
        ),
        SimpleNamespace(
            output_text=json.dumps(
                {
                    "answer": "Project Atlas uses PostgreSQL.",
                }
            )
        ),
    ]

    generator = AnswerGenerator(provider)
    retrieved = [
        {
            "id": "mem-db",
            "entity_id": "ent-1",
            "entity_name": "Project Atlas",
            "attribute": "database",
            "value": "PostgreSQL",
            "context": "production",
            "status": "ACTIVE",
            "confidence_score": 0.91,
            "source_id": "src-db",
            "source_name": "DB Spec",
        },
        {
            "id": "mem-py",
            "entity_id": "ent-1",
            "entity_name": "Project Atlas",
            "attribute": "python_version",
            "value": "3.12",
            "context": "production",
            "status": "ACTIVE",
            "confidence_score": 0.90,
            "source_id": "src-py",
            "source_name": "Py Spec",
        },
        {
            "id": "mem-unrelated",
            "entity_id": "ent-2",
            "entity_name": "Other Service",
            "attribute": "database",
            "value": "MySQL",
            "context": "production",
            "status": "ACTIVE",
            "confidence_score": 0.85,
            "source_id": "src-other",
            "source_name": "Other Spec",
        },
    ]

    resp = generator.generate(
        question="Which database does Project Atlas use?",
        memories=retrieved,
        conflicts=[],
        query_intent={"entity": "Project Atlas", "attribute": "database", "intent": "current"},
    )

    assert resp["answerable"] is True
    assert resp["answer"] == "Project Atlas uses PostgreSQL."
    assert "Python 3.12" not in resp["answer"]
    assert "MySQL" not in resp["answer"]
    assert resp["evidence_memory_ids"] == ["mem-db"]
    assert [m["id"] for m in resp["memories_used"]] == ["mem-db"]
    assert [s["source_id"] for s in resp["sources"]] == ["src-db"]
    assert len(resp["rejected_evidence"]) == 2
    assert resp["answer_generation_method"] == "gemini:gemini-4-hydrogen"

    # Prove Stage 2 received ONLY validated memories (mem-db) and never mem-py or mem-unrelated
    assert provider._client.interactions.create.call_count == 2
    stage2_kwargs = provider._client.interactions.create.call_args_list[1].kwargs
    stage2_input = stage2_kwargs["input"]
    assert "mem-db" in stage2_input
    assert "mem-py" not in stage2_input
    assert "Python 3.12" not in stage2_input
    assert "mem-unrelated" not in stage2_input
    assert "MySQL" not in stage2_input


def test_no_final_answer_call_when_all_proposed_evidence_ids_fail_validation():
    provider = GeminiProvider(api_key="", model="gemini-4-hydrogen")
    provider._client = MagicMock()
    provider._client.interactions.create.return_value = SimpleNamespace(
        output_text=json.dumps(
            {
                "answer": "Project Atlas uses AWS.",
                "answerable": True,
                "evidence_memory_ids": ["mem-py", "fabricated-id"],
                "reasoning_summary": "Selected wrong attribute and fabricated ID.",
            }
        )
    )

    generator = AnswerGenerator(provider)
    retrieved = [
        {
            "id": "mem-py",
            "entity_id": "ent-1",
            "entity_name": "Project Atlas",
            "attribute": "python_version",
            "value": "3.12",
            "context": "production",
            "status": "ACTIVE",
            "confidence_score": 0.9,
            "source_id": "src-py",
        }
    ]

    resp = generator.generate(
        question="Which cloud provider does Project Atlas use?",
        memories=retrieved,
        conflicts=[],
        query_intent={"entity": "Project Atlas", "attribute": "cloud_provider", "intent": "current"},
    )
    assert resp["answerable"] is False
    assert resp["confidence"] == 0.0
    assert resp["memories_used"] == []
    assert resp["sources"] == []
    assert resp["evidence_memory_ids"] == []
    assert provider._client.interactions.create.call_count == 1


def test_no_final_answer_call_when_gemini_initially_says_unanswerable():
    provider = GeminiProvider(api_key="", model="gemini-4-hydrogen")
    provider._client = MagicMock()
    provider._client.interactions.create.return_value = SimpleNamespace(
        output_text=json.dumps(
            {
                "answer": "",
                "answerable": False,
                "evidence_memory_ids": [],
                "reasoning_summary": "No cloud_provider attribute exists for Project Atlas.",
            }
        )
    )

    generator = AnswerGenerator(provider)
    retrieved = [
        {
            "id": "mem-db",
            "entity_id": "ent-1",
            "entity_name": "Project Atlas",
            "attribute": "database",
            "value": "PostgreSQL",
            "context": "production",
            "status": "ACTIVE",
            "confidence_score": 0.9,
            "source_id": "src-db",
        }
    ]

    resp = generator.generate(
        question="Which cloud provider does Project Atlas use?",
        memories=retrieved,
        conflicts=[],
        query_intent={"entity": "Project Atlas", "attribute": "cloud_provider", "intent": "current"},
    )
    assert resp["answerable"] is False
    assert resp["confidence"] == 0.0
    assert resp["memories_used"] == []
    assert resp["sources"] == []
    assert resp["evidence_memory_ids"] == []
    assert provider._client.interactions.create.call_count == 1


def test_app_wires_shared_entity_resolver_into_answer_generator(services):
    assert services["retrieval_service"].answer_generator.entity_resolver is services["entity_resolver"]


def test_end_to_end_registered_alias_query_through_flask_app(client, services):
    ms = services["memory_service"]

    ingested = ms.ingest_structured_fact(
        ExtractedFact(
            entity="Server A",
            entity_type="server",
            attribute="python_version",
            value="3.12",
        ),
        source_type="deployment_report",
        source_name="Server Spec",
    )
    memory_id = ingested["memory_id"]
    entity_id = ingested["entity_id"]

    alias_resp = client.post(
        f"/api/entities/{entity_id}/aliases",
        json={"alias": "Compute Core"},
    )
    assert alias_resp.status_code == 200
    assert "Compute Core" in alias_resp.get_json()["entity"]["aliases"]

    query_resp = client.post(
        "/api/query",
        json={"question": "What Python version does Compute Core use?"},
    )
    assert query_resp.status_code == 200
    data = query_resp.get_json()
    assert data["answerable"] is True
    assert data["evidence_memory_ids"] == [memory_id]
    assert "3.12" in data["answer"]
    assert len(data["memories_used"]) == 1
    assert data["memories_used"][0]["entity_id"] == entity_id
    assert data["memories_used"][0]["entity_name"] == "Server A"
    assert len(data["sources"]) == 1
    assert data["sources"][0]["source_name"] == "Server Spec"
    assert data["answer_generation_method"] == "deterministic_fallback"


def test_gemini_429_triggers_cooldown_and_skips_repeated_calls_until_expiry(services, monkeypatch):
    import backend.providers.gemini_provider as gp_mod

    ms = services["memory_service"]
    rs = services["retrieval_service"]
    provider = services["provider"]

    ms.ingest_structured_fact(
        ExtractedFact(entity="Project Atlas", entity_type="service", attribute="database", value="PostgreSQL"),
        source_type="deployment_report",
        source_name="Atlas Spec",
    )

    now = {"t": 1000.0}
    monkeypatch.setattr(gp_mod.time, "monotonic", lambda: now["t"])

    provider.cooldown_seconds = 30.0
    mock_client = MagicMock()
    mock_client.interactions.create.side_effect = RuntimeError(
        "Error code: 429 - {'error': {'message': 'Rate limit exceeded', 'code': 'too_many_requests'}}"
    )
    provider._client = mock_client

    # First query hits 429 on parse_query -> activates cooldown -> select_evidence skips Gemini
    resp1 = rs.answer_question("Which database does Project Atlas use?")
    assert mock_client.interactions.create.call_count == 1
    assert resp1["answerable"] is True
    assert "PostgreSQL" in resp1["answer"]
    assert resp1["answer_generation_method"] == "deterministic_fallback"
    assert resp1["query_intent"]["parsing_source"] == "deterministic_fallback"

    # Second query during cooldown must not call Gemini at all
    resp2 = rs.answer_question("Which database does Project Atlas use?")
    assert mock_client.interactions.create.call_count == 1
    assert resp2["answer_generation_method"] == "deterministic_fallback"

    # After cooldown expires, Gemini is attempted again
    now["t"] += 31.0
    mem_id = resp1["evidence_memory_ids"][0]
    mock_client.interactions.create.side_effect = [
        SimpleNamespace(
            output_text=json.dumps(
                {
                    "entity": "Project Atlas",
                    "attribute": "database",
                    "time_reference": None,
                    "context": None,
                    "intent": "current",
                }
            )
        ),
        SimpleNamespace(
            output_text=json.dumps(
                {
                    "answer": "",
                    "answerable": True,
                    "evidence_memory_ids": [mem_id],
                    "reasoning_summary": "Matched active database record.",
                }
            )
        ),
        SimpleNamespace(
            output_text=json.dumps({"answer": "Project Atlas uses PostgreSQL."})
        ),
    ]
    resp3 = rs.answer_question("Which database does Project Atlas use?")
    assert mock_client.interactions.create.call_count == 4
    assert resp3["answer"] == "Project Atlas uses PostgreSQL."
    assert resp3["answer_generation_method"].startswith("gemini:")


def test_gemini_timeout_activates_cooldown_and_configures_bounded_http_options(monkeypatch):
    from google import genai

    captured = {}

    class DummyClient:
        def __init__(self, api_key="", http_options=None):
            captured["api_key"] = api_key
            captured["http_options"] = http_options
            self.interactions = MagicMock()

    monkeypatch.setattr(genai, "Client", DummyClient)

    provider = GeminiProvider(
        api_key="AIzaDummyKeyForInitTest",
        model="gemini-3.8-flash",
        request_timeout_seconds=7.5,
        cooldown_seconds=15.0,
    )
    assert captured["http_options"].timeout == 7500
    assert captured["http_options"].retry_options.attempts == 1

    provider._client.interactions.create.side_effect = TimeoutError("Request timed out")
    parsed = provider.parse_query("Which database does Project Atlas use?")
    assert parsed["parsing_source"] == "deterministic_fallback"
    assert provider._client.interactions.create.call_args.kwargs["timeout"] == 7.5
    assert provider._is_in_cooldown() is True


def test_model_and_thinking_level_configuration_validation(monkeypatch):
    import pytest
    from backend.config import Config

    monkeypatch.delenv("GEMINI_MODEL", raising=False)
    monkeypatch.delenv("GEMINI_THINKING_LEVEL", raising=False)
    cfg = Config.from_env()
    assert cfg.gemini_model == "gemini-3.6-flash"
    assert cfg.gemini_thinking_level == "minimal"
    assert cfg.gemini_request_timeout_seconds == 10.0
    assert cfg.gemini_query_budget_seconds == 24.0

    monkeypatch.setenv("GEMINI_MODEL", "gemini-3.8-flash")
    monkeypatch.setenv("GEMINI_THINKING_LEVEL", "low")
    cfg_env = Config.from_env()
    assert cfg_env.gemini_model == "gemini-3.8-flash"
    assert cfg_env.gemini_thinking_level == "low"

    with pytest.raises(ValueError, match="not supported"):
        Config.from_env({"gemini_model": "gemini-3.8-flash", "gemini_thinking_level": "minimal"})

    with pytest.raises(ValueError, match="not supported"):
        Config.from_env({"gemini_model": "gemini-3.6-flash", "gemini_thinking_level": "xhigh"})

    with pytest.raises(ValueError, match="Unsupported GEMINI_THINKING_LEVEL"):
        GeminiProvider(model="gemini-3.6-flash", thinking_level="ultra")


def test_thinking_level_propagates_to_all_three_query_operations(services):
    ms = services["memory_service"]
    rs = services["retrieval_service"]
    provider = services["provider"]

    ingested = ms.ingest_structured_fact(
        ExtractedFact(entity="Project Atlas", entity_type="service", attribute="database", value="PostgreSQL"),
        source_type="deployment_report",
        source_name="Atlas Spec",
    )
    mem_id = ingested["memory_id"]

    provider.model = "gemini-3.6-flash"
    provider.thinking_level = "minimal"
    mock_client = MagicMock()
    mock_client.interactions.create.side_effect = [
        SimpleNamespace(
            output_text=json.dumps(
                {
                    "entity": "Project Atlas",
                    "attribute": "database",
                    "time_reference": None,
                    "context": None,
                    "intent": "current",
                }
            )
        ),
        SimpleNamespace(
            output_text=json.dumps(
                {
                    "answer": "",
                    "answerable": True,
                    "evidence_memory_ids": [mem_id],
                    "reasoning_summary": "Matched active database record.",
                }
            )
        ),
        SimpleNamespace(
            output_text=json.dumps({"answer": "Project Atlas uses PostgreSQL."})
        ),
    ]
    provider._client = mock_client

    resp = rs.answer_question("Which database does Project Atlas use?")
    assert resp["answerable"] is True
    assert resp["answer_generation_method"] == "gemini:gemini-3.6-flash"
    assert mock_client.interactions.create.call_count == 3
    for call in mock_client.interactions.create.call_args_list:
        assert call.kwargs["generation_config"] == {"thinking_level": "minimal"}


def test_total_query_budget_exhaustion_stops_gemini_and_uses_fallback(services, monkeypatch):
    import backend.providers.gemini_provider as gp_mod

    ms = services["memory_service"]
    rs = services["retrieval_service"]
    provider = services["provider"]

    ingested = ms.ingest_structured_fact(
        ExtractedFact(entity="Project Atlas", entity_type="service", attribute="database", value="PostgreSQL"),
        source_type="deployment_report",
        source_name="Atlas Spec",
    )
    mem_id = ingested["memory_id"]

    now = {"t": 500.0}
    monkeypatch.setattr(gp_mod.time, "monotonic", lambda: now["t"])
    provider.query_budget_seconds = 20.0
    provider.request_timeout_seconds = 10.0

    def fake_create(**kwargs):
        if mock_client.interactions.create.call_count == 1:
            # parse_query takes 12s -> 8s remaining
            now["t"] += 12.0
            return SimpleNamespace(
                output_text=json.dumps(
                    {
                        "entity": "Project Atlas",
                        "attribute": "database",
                        "time_reference": None,
                        "context": None,
                        "intent": "current",
                    }
                )
            )
        # select_evidence receives remaining 8s timeout and consumes 9s -> budget exhausted
        now["t"] += 9.0
        return SimpleNamespace(
            output_text=json.dumps(
                {
                    "answer": "",
                    "answerable": True,
                    "evidence_memory_ids": [mem_id],
                    "reasoning_summary": "Matched active database record.",
                }
            )
        )

    mock_client = MagicMock()
    mock_client.interactions.create.side_effect = fake_create
    provider._client = mock_client

    resp = rs.answer_question("Which database does Project Atlas use?")
    # Stage 1 & 2 ran (2 calls); Stage 3 skipped Gemini due to exhausted 20s total budget
    assert mock_client.interactions.create.call_count == 2
    assert mock_client.interactions.create.call_args_list[0].kwargs["timeout"] == 10.0
    assert mock_client.interactions.create.call_args_list[1].kwargs["timeout"] == 8.0
    assert resp["answerable"] is True
    assert resp["evidence_memory_ids"] == [mem_id]
    assert "PostgreSQL" in resp["answer"]
    assert resp["answer_generation_method"] == "deterministic_fallback"
    assert len(resp["sources"]) == 1


def test_embedding_warmup_success_and_graceful_failure(tmp_path, monkeypatch):
    import sys
    from types import ModuleType
    from backend.app import create_app

    # 1. Warm-up success during create_app(use_transformer_embeddings=True)
    encode_calls = []

    class FakeModel:
        def __init__(self, model_name, **kwargs):
            self.model_name = model_name

        def encode(self, texts, normalize_embeddings=True):
            encode_calls.append(texts)
            return [[0.5] + [0.0] * 383 for _ in texts]

    fake_mod = ModuleType("sentence_transformers")
    fake_mod.SentenceTransformer = FakeModel
    monkeypatch.setitem(sys.modules, "sentence_transformers", fake_mod)

    app_ok = create_app(
        config_overrides={
            "database_url": "sqlite:///:memory:",
            "faiss_index_path": str(tmp_path / "faiss_ok"),
            "gemini_api_key": "",
        },
        use_transformer_embeddings=True,
    )
    try:
        vs_ok = app_ok.extensions["memorymesh"]["vector_store"]
        assert vs_ok.embedder._model is not None
        assert vs_ok.embedder._model_load_failed is False
        vec = vs_ok.embedder.embed("Project Atlas database")
        assert len(vec) == 384
        assert len(encode_calls) == 1
    finally:
        app_ok.extensions["memorymesh"]["db"].close()

    # 2. Warm-up failure never blocks Flask startup and preserves hash fallback
    class BrokenModel:
        def __init__(self, *args, **kwargs):
            raise RuntimeError("offline model download failure")

    fake_bad_mod = ModuleType("sentence_transformers")
    fake_bad_mod.SentenceTransformer = BrokenModel
    monkeypatch.setitem(sys.modules, "sentence_transformers", fake_bad_mod)

    app_fallback = create_app(
        config_overrides={
            "database_url": "sqlite:///:memory:",
            "faiss_index_path": str(tmp_path / "faiss_bad"),
            "gemini_api_key": "",
        },
        use_transformer_embeddings=True,
    )
    try:
        vs_bad = app_fallback.extensions["memorymesh"]["vector_store"]
        assert vs_bad.embedder._model is None
        assert vs_bad.embedder._model_load_failed is True
        vec = vs_bad.embedder.embed("Project Atlas database")
        assert len(vec) == 384
        assert float((vec * vec).sum()) > 0.99
    finally:
        app_fallback.extensions["memorymesh"]["db"].close()


def test_budget_clamped_timeout_does_not_activate_global_cooldown(services, monkeypatch):
    import backend.providers.gemini_provider as gp_mod

    ms = services["memory_service"]
    rs = services["retrieval_service"]
    provider = services["provider"]

    ingested = ms.ingest_structured_fact(
        ExtractedFact(entity="Project Atlas", entity_type="service", attribute="database", value="PostgreSQL"),
        source_type="deployment_report",
        source_name="Atlas Spec",
    )
    mem_id = ingested["memory_id"]

    now = {"t": 1000.0}
    monkeypatch.setattr(gp_mod.time, "monotonic", lambda: now["t"])
    assert provider.query_budget_seconds == 24.0
    assert provider.request_timeout_seconds == 10.0

    def fake_create(**kwargs):
        idx = mock_client.interactions.create.call_count
        if idx == 1:
            # Stage 1 takes 9s -> 15s remaining -> Stage 2 gets 10s
            now["t"] += 9.0
            return SimpleNamespace(
                output_text=json.dumps(
                    {
                        "entity": "Project Atlas",
                        "attribute": "database",
                        "time_reference": None,
                        "context": None,
                        "intent": "current",
                    }
                )
            )
        if idx == 2:
            # Stage 2 takes 8s -> 7s remaining (< 10s per-call timeout)
            now["t"] += 8.0
            return SimpleNamespace(
                output_text=json.dumps(
                    {
                        "answer": "",
                        "answerable": True,
                        "evidence_memory_ids": [mem_id],
                        "reasoning_summary": "Matched PostgreSQL record.",
                    }
                )
            )
        if idx == 3:
            # Stage 3 gets budget-clamped timeout (7.0s) and times out locally
            raise TimeoutError("Request timed out")
        # Next query must still reach Gemini because cooldown was NOT activated
        if idx == 4:
            return SimpleNamespace(
                output_text=json.dumps(
                    {
                        "entity": "Project Atlas",
                        "attribute": "database",
                        "time_reference": None,
                        "context": None,
                        "intent": "current",
                    }
                )
            )
        if idx == 5:
            return SimpleNamespace(
                output_text=json.dumps(
                    {
                        "answer": "",
                        "answerable": True,
                        "evidence_memory_ids": [mem_id],
                        "reasoning_summary": "Matched PostgreSQL record.",
                    }
                )
            )
        return SimpleNamespace(output_text=json.dumps({"answer": "Project Atlas uses PostgreSQL."}))

    mock_client = MagicMock()
    mock_client.interactions.create.side_effect = fake_create
    provider._client = mock_client

    resp1 = rs.answer_question("Which database does Project Atlas use?")
    assert mock_client.interactions.create.call_args_list[2].kwargs["timeout"] == 7.0
    assert resp1["answerable"] is True
    assert "PostgreSQL" in resp1["answer"]
    assert resp1["answer_generation_method"] == "deterministic_fallback"
    assert provider._is_in_cooldown() is False

    # Subsequent query is NOT blocked by cooldown
    resp2 = rs.answer_question("Which database does Project Atlas use?")
    assert mock_client.interactions.create.call_count == 6
    assert resp2["answer"] == "Project Atlas uses PostgreSQL."
    assert resp2["answer_generation_method"].startswith("gemini:")


def test_503_and_clamped_429_and_independent_timeout_activate_cooldown(services, monkeypatch):
    import backend.providers.gemini_provider as gp_mod

    provider = services["provider"]
    now = {"t": 2000.0}
    monkeypatch.setattr(gp_mod.time, "monotonic", lambda: now["t"])
    provider.cooldown_seconds = 60.0
    provider.request_timeout_seconds = 10.0

    # 1. Independent (unclamped) 10s timeout triggers cooldown
    mock_client = MagicMock()
    mock_client.interactions.create.side_effect = TimeoutError("upstream read timed out")
    provider._client = mock_client
    parsed = provider.parse_query("Which database does Project Atlas use?")
    assert parsed["parsing_source"] == "deterministic_fallback"
    assert provider._is_in_cooldown() is True

    # Reset cooldown and test 503 error
    provider._cooldown_until = 0.0
    mock_client.interactions.create.side_effect = RuntimeError("Error code: 503 - service_unavailable")
    parsed_503 = provider.parse_query("Which database does Project Atlas use?")
    assert parsed_503["parsing_source"] == "deterministic_fallback"
    assert provider._is_in_cooldown() is True

    # Reset cooldown and test 429 error during a budget-clamped call (remaining=4s < 10s)
    provider._cooldown_until = 0.0
    mock_client.interactions.create.side_effect = RuntimeError("Error code: 429 - too_many_requests")
    with provider.query_budget(4.0):
        parsed_429 = provider.parse_query("Which database does Project Atlas use?")
    assert mock_client.interactions.create.call_args.kwargs["timeout"] == 4.0
    assert parsed_429["parsing_source"] == "deterministic_fallback"
    assert provider._is_in_cooldown() is True


def test_default_24s_budget_exhaustion_uses_deterministic_fallback(services, monkeypatch):
    import backend.providers.gemini_provider as gp_mod

    ms = services["memory_service"]
    rs = services["retrieval_service"]
    provider = services["provider"]

    ingested = ms.ingest_structured_fact(
        ExtractedFact(entity="Project Atlas", entity_type="service", attribute="database", value="PostgreSQL"),
        source_type="deployment_report",
        source_name="Atlas Spec",
    )
    mem_id = ingested["memory_id"]

    now = {"t": 3000.0}
    monkeypatch.setattr(gp_mod.time, "monotonic", lambda: now["t"])
    assert services["config"].gemini_query_budget_seconds == 24.0
    assert provider.query_budget_seconds == 24.0

    def fake_create(**kwargs):
        if mock_client.interactions.create.call_count == 1:
            # Stage 1 takes 15s -> 9s remaining (< 10s)
            now["t"] += 15.0
            return SimpleNamespace(
                output_text=json.dumps(
                    {
                        "entity": "Project Atlas",
                        "attribute": "database",
                        "time_reference": None,
                        "context": None,
                        "intent": "current",
                    }
                )
            )
        # Stage 2 gets remaining 9s timeout and consumes 10s -> 24s budget exhausted
        now["t"] += 10.0
        return SimpleNamespace(
            output_text=json.dumps(
                {
                    "answer": "",
                    "answerable": True,
                    "evidence_memory_ids": [mem_id],
                    "reasoning_summary": "Matched PostgreSQL record.",
                }
            )
        )

    mock_client = MagicMock()
    mock_client.interactions.create.side_effect = fake_create
    provider._client = mock_client

    resp = rs.answer_question("Which database does Project Atlas use?")
    assert mock_client.interactions.create.call_count == 2
    assert mock_client.interactions.create.call_args_list[0].kwargs["timeout"] == 10.0
    assert mock_client.interactions.create.call_args_list[1].kwargs["timeout"] == 9.0
    assert resp["answerable"] is True
    assert resp["evidence_memory_ids"] == [mem_id]
    assert "PostgreSQL" in resp["answer"]
    assert resp["answer_generation_method"] == "deterministic_fallback"
    assert provider._is_in_cooldown() is False


def test_historical_database_query_retrieves_previous_database_not_framework(services):
    ms = services["memory_service"]
    rs = services["retrieval_service"]

    ms.ingest_structured_fact(
        ExtractedFact(entity="Project Atlas", entity_type="service", attribute="backend_framework", value="Flask"),
        source_name="Atlas Spec",
    )
    ms.ingest_structured_fact(
        ExtractedFact(
            entity="Project Atlas",
            entity_type="service",
            attribute="database",
            value="MySQL",
            valid_from="2025-11-01",
            valid_to="2026-01-31",
            is_historical=True,
        ),
        source_name="Legacy Spec",
    )
    ms.ingest_structured_fact(
        ExtractedFact(
            entity="Project Atlas",
            entity_type="service",
            attribute="database",
            value="PostgreSQL",
            valid_from="2026-02-01",
            is_explicit_update=True,
        ),
        source_name="Migration Spec",
    )

    resp = rs.answer_question("Which database did Project Atlas use previously?")
    assert resp["query_intent"]["attribute"] == "database"
    assert resp["query_intent"]["intent"] == "historical"
    assert resp["answerable"] is True
    assert "MySQL" in resp["answer"]
    assert "Flask" not in resp["answer"]
    assert len(resp["memories_used"]) == 1
    assert resp["memories_used"][0]["attribute"] == "database"
    assert resp["memories_used"][0]["value"] == "MySQL"


def test_unsupported_cloud_region_and_null_attribute_never_return_unrelated_memories(services):
    ms = services["memory_service"]
    rs = services["retrieval_service"]
    provider = services["provider"]

    # Seed the exact 6 unrelated attributes observed on Project Atlas
    facts = [
        ("primary_programming_language", "Python"),
        ("database", "PostgreSQL"),
        ("backend_framework", "Flask"),
        ("start_date", "2026-01"),
        ("project_lead", "Rahul"),
        ("deployment_platform", "AWS"),
    ]
    seeded_ids = []
    for attr, val in facts:
        ing = ms.ingest_structured_fact(
            ExtractedFact(entity="Project Atlas", entity_type="service", attribute=attr, value=val),
            source_name="Web Console",
        )
        seeded_ids.append(ing["memory_id"])

    # 1. Deterministic mode for "What cloud region does Project Atlas use?"
    for q in (
        "What cloud region does Project Atlas use?",
        "Which cloud region does Project Atlas run in?",
    ):
        resp = rs.answer_question(q)
        assert resp["query_intent"]["attribute"] == "cloud_region"
        assert resp["answerable"] is False
        assert resp["evidence_memory_ids"] == []
        assert resp["memories_used"] == []
        assert resp["sources"] == []
        assert resp["confidence"] == 0.0

    # 2. Even if Gemini returns attribute=None and tries to use all 6 memories,
    #    Python validation MUST reject attribute: null for a specific question.
    mock_client = MagicMock()
    mock_client.interactions.create.side_effect = [
        SimpleNamespace(
            output_text=json.dumps(
                {
                    "entity": "Project Atlas",
                    "attribute": None,
                    "time_reference": None,
                    "context": None,
                    "intent": "current",
                }
            )
        ),
        SimpleNamespace(
            output_text=json.dumps(
                {
                    "answer": "Project Atlas uses Python, PostgreSQL, Flask, AWS.",
                    "answerable": True,
                    "evidence_memory_ids": seeded_ids,
                    "reasoning_summary": "Listed all Project Atlas memories.",
                }
            )
        ),
    ]
    provider._client = mock_client

    resp_null = rs.answer_question("What cloud region does Project Atlas use?")
    assert resp_null["answerable"] is False
    assert resp_null["evidence_memory_ids"] == []
    assert resp_null["memories_used"] == []
    assert resp_null["sources"] == []
    assert resp_null["confidence"] == 0.0
    assert len(resp_null["rejected_evidence"]) == 6
    assert all(r["reason"] == "missing_query_attribute" for r in resp_null["rejected_evidence"])
    # Stage 3 must never be invoked after all proposed IDs fail validation
    assert mock_client.interactions.create.call_count == 2

    # 3. Deterministic fallback when attribute=None (e.g. "Which cloud provider does Project Atlas use?" offline)
    provider._client = None
    resp_det_null = rs.answer_question("Which cloud provider does Project Atlas use?")
    assert resp_det_null["query_intent"]["attribute"] is None
    assert resp_det_null["answerable"] is False
    assert resp_det_null["evidence_memory_ids"] == []
    assert resp_det_null["memories_used"] == []
    assert resp_det_null["sources"] == []


def test_project_atlas_programming_language_matches_primary_programming_language(services):
    from backend.core.answer_generator import _attributes_compatible

    # Canonical compatibility works symmetrically across all required variants
    variants = (
        "programming_language",
        "primary_programming_language",
        "primary language",
        "main programming language",
    )
    for a in variants:
        for b in variants:
            assert _attributes_compatible(a, b) is True

    # Unrelated and partial attributes remain strictly rejected
    assert _attributes_compatible("programming_language", "database") is False
    assert _attributes_compatible("programming_language", "backend_framework") is False
    assert _attributes_compatible("cloud_provider", "provider") is False

    ms = services["memory_service"]
    rs = services["retrieval_service"]
    provider = services["provider"]

    py_ing = ms.ingest_structured_fact(
        ExtractedFact(
            entity="Project Atlas",
            entity_type="service",
            attribute="primary_programming_language",
            value="Python",
            context="development",
        ),
        source_name="Web Console",
    )
    py_id = py_ing["memory_id"]
    ms.ingest_structured_fact(
        ExtractedFact(entity="Project Atlas", entity_type="service", attribute="database", value="PostgreSQL"),
        source_name="Web Console",
    )
    ms.ingest_structured_fact(
        ExtractedFact(entity="Project Atlas", entity_type="service", attribute="backend_framework", value="Flask"),
        source_name="Web Console",
    )

    # Retrieval canonicalizes query attribute when scoring candidate memories
    cands = rs.retriever.retrieve_for_query(
        question="Which programming language does Project Atlas use?",
        entity_mention="Project Atlas",
        attribute="programming_language",
        intent="current",
    )
    assert cands[0].memory.id == py_id
    assert "attribute_match" in cands[0].match_signals

    # End-to-end query where Gemini parse_query returns "programming_language"
    provider.model = "gemini-3.5-flash-lite"
    mock_client = MagicMock()
    mock_client.interactions.create.side_effect = [
        SimpleNamespace(
            output_text=json.dumps(
                {
                    "entity": "Project Atlas",
                    "attribute": "programming_language",
                    "time_reference": None,
                    "context": None,
                    "intent": "current",
                }
            )
        ),
        SimpleNamespace(
            output_text=json.dumps(
                {
                    "answer": "",
                    "answerable": True,
                    "evidence_memory_ids": [py_id],
                    "reasoning_summary": f"Memory {py_id} states Project Atlas's primary programming language is Python.",
                }
            )
        ),
        SimpleNamespace(
            output_text=json.dumps({"answer": "Project Atlas uses Python as its primary programming language."})
        ),
    ]
    provider._client = mock_client

    resp = rs.answer_question("Which programming language does Project Atlas use?")
    assert resp["answerable"] is True
    assert resp["query_intent"]["attribute"] == "primary_programming_language"
    assert resp["query_intent"]["parsing_source"] == "gemini:gemini-3.5-flash-lite"
    assert resp["answer_generation_method"] == "gemini:gemini-3.5-flash-lite"
    assert resp["evidence_memory_ids"] == [py_id]
    assert resp["rejected_evidence"] == []
    assert "Python" in resp["answer"]
    assert len(resp["sources"]) == 1
