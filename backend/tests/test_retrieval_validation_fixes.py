"""Focused regression tests for conversational entity carryover, possessive/subunit resolution,
count compatibility, start_date temporal eligibility, and strict Stage 2 evidence validation."""

from __future__ import annotations

import json
from types import SimpleNamespace
from unittest.mock import MagicMock

from backend.core.answer_generator import _attributes_compatible, _extract_explicit_count
from backend.core.entity_resolver import normalize_entity_key
from backend.models.memory import ExtractedFact, MemoryStatus
from backend.providers.gemini_provider import normalize_attribute_name


def _seed_atlas_core(ms, include_priya_lead: bool = True):
    ms.ingest_structured_fact(
        ExtractedFact(
            entity="Project Atlas",
            entity_type="project",
            attribute="primary_programming_language",
            value="Python",
            context="general",
        ),
        source_name="Atlas Kickoff Note",
    )
    ms.ingest_structured_fact(
        ExtractedFact(
            entity="Project Atlas",
            entity_type="project",
            attribute="backend_framework",
            value="Flask",
            context="general",
        ),
        source_name="Atlas Kickoff Note",
    )
    ms.ingest_structured_fact(
        ExtractedFact(
            entity="Project Atlas",
            entity_type="project",
            attribute="deployment_platform",
            value="AWS",
            context="general",
        ),
        source_name="Deployment Log",
    )
    ms.ingest_structured_fact(
        ExtractedFact(
            entity="Project Atlas",
            entity_type="project",
            attribute="start_date",
            value="2026-01",
            context="general",
        ),
        source_name="Atlas Kickoff Note",
    )
    ms.ingest_structured_fact(
        ExtractedFact(
            entity="Project Atlas",
            entity_type="project",
            attribute="maintainer",
            value="team of five developers",
            context="general",
        ),
        source_name="Atlas Kickoff Note",
    )
    if include_priya_lead:
        ms.ingest_structured_fact(
            ExtractedFact(
                entity="Project Atlas",
                entity_type="project",
                attribute="project_lead",
                value="Priya",
                context="general",
            ),
            source_name="Atlas Kickoff Note",
        )
    ms.ingest_structured_fact(
        ExtractedFact(
            entity="Project Atlas frontend team",
            entity_type="team",
            attribute="team_lead",
            value="Priya",
            context="general",
        ),
        source_name="Team Spec",
    )
    ms.ingest_structured_fact(
        ExtractedFact(
            entity="Project Atlas frontend team",
            entity_type="team",
            attribute="developer_count",
            value="two",
            context="general",
        ),
        source_name="Team Spec",
    )


def test_1_and_2_conversational_pronoun_carryover_for_backend_and_cloud_platform(app, client):
    svc = app.extensions["memorymesh"]
    ms = svc["memory_service"]
    _seed_atlas_core(ms)

    conv_id = client.post("/api/conversations", json={"title": "Atlas Session"}).get_json()["conversation"]["id"]

    # Turn 1 establishes Project Atlas in this conversation
    t1 = client.post(
        f"/api/conversations/{conv_id}/messages",
        json={"question": "Which programming language does Project Atlas use?"},
    )
    assert t1.status_code == 201
    assert t1.get_json()["message"]["response"]["answerable"] is True
    assert "Python" in t1.get_json()["message"]["answer"]

    # Turn 2: "Which backend framework does it use?" -> resolves "it" to Project Atlas -> Flask
    t2 = client.post(
        f"/api/conversations/{conv_id}/messages",
        json={"question": "Which backend framework does it use?"},
    )
    assert t2.status_code == 201
    r2 = t2.get_json()["message"]["response"]
    assert r2["answerable"] is True
    assert "Flask" in r2["answer"]
    assert r2["query_intent"]["entity"] == "Project Atlas"

    # Turn 3: "Which cloud platform does it use?" -> resolves "it" -> Project Atlas, cloud_platform -> deployment_platform -> AWS
    t3 = client.post(
        f"/api/conversations/{conv_id}/messages",
        json={"question": "Which cloud platform does it use?"},
    )
    assert t3.status_code == 201
    r3 = t3.get_json()["message"]["response"]
    assert r3["answerable"] is True
    assert "AWS" in r3["answer"]
    assert r3["query_intent"]["entity"] == "Project Atlas"
    assert r3["query_intent"]["attribute"] == "deployment_platform"

    # Separate conversation MUST NOT inherit Project Atlas from Atlas Session
    other_conv_id = client.post("/api/conversations", json={"title": "Unrelated Session"}).get_json()["conversation"]["id"]
    t_other = client.post(
        f"/api/conversations/{other_conv_id}/messages",
        json={"question": "Which backend framework does it use?"},
    )
    assert t_other.status_code == 201
    assert t_other.get_json()["message"]["response"]["answerable"] is False

    # Standalone /api/query remains stateless and abstains on unresolved "it"
    stateless = client.post("/api/query", json={"question": "Which backend framework does it use?"})
    assert stateless.status_code == 200
    assert stateless.get_json()["answerable"] is False


def test_3_possessive_normalization_and_frontend_team_lead_query(services):
    ms = services["memory_service"]
    rs = services["retrieval_service"]
    _seed_atlas_core(ms)

    assert normalize_entity_key("Project Atlas's frontend team") == "project atlas frontend team"
    assert normalize_entity_key("Project Atlas\u2019s frontend team") == "project atlas frontend team"
    assert normalize_entity_key("Project Atlas\u2019 frontend team") == "project atlas frontend team"
    assert normalize_entity_key("Project Atlas frontend team") == "project atlas frontend team"

    resp = rs.answer_question("Who leads the frontend team of Project Atlas?")
    assert resp["answerable"] is True
    assert "Priya" in resp["answer"]
    assert resp["memories_used"][0]["entity_name"] == "Project Atlas frontend team"


def test_4_explicit_maintainer_count_compatible_while_vague_descriptions_rejected(services):
    ms = services["memory_service"]
    rs = services["retrieval_service"]
    _seed_atlas_core(ms)

    assert normalize_attribute_name("developers count") == "developer_count"
    assert normalize_attribute_name("number of developers") == "developer_count"
    assert normalize_attribute_name("headcount") == "developer_count"
    assert _extract_explicit_count("team of five developers") == 5
    assert _extract_explicit_count("several developers") is None
    assert _extract_explicit_count("core engineering team") is None

    assert _attributes_compatible("developer_count", "maintainer", mem_value="team of five developers") is True
    assert _attributes_compatible("developer_count", "maintainer", mem_value="a small dedicated team") is False

    resp = rs.answer_question("How many developers maintain Project Atlas?")
    assert resp["answerable"] is True
    assert "five" in resp["answer"].lower() or "5" in resp["answer"]

    # Negative check: vague maintainer description without explicit count must abstain
    ms.ingest_structured_fact(
        ExtractedFact(
            entity="Service B",
            entity_type="service",
            attribute="maintainer",
            value="core platform engineering group",
            context="general",
        ),
        source_name="Service Doc",
    )
    vague_resp = rs.answer_question("How many developers maintain Service B?")
    assert vague_resp["answerable"] is False


def test_5_partial_frontend_team_resolution_scoped_by_conversation_and_relationship(services):
    ms = services["memory_service"]
    rs = services["retrieval_service"]
    _seed_atlas_core(ms)

    # Connected by entity relationship -> resolves cleanly to "Project Atlas frontend team"
    resp = rs.answer_question("How many developers are in the frontend team?")
    assert resp["answerable"] is True
    assert "two" in resp["answer"].lower() or "2" in resp["answer"]
    assert resp["memories_used"][0]["entity_name"] == "Project Atlas frontend team"

    # When a second unrelated entity also has a "frontend team", standalone query MUST abstain (ambiguous),
    # whereas conversation history mentioning Project Atlas disambiguates cleanly!
    ms.ingest_structured_fact(
        ExtractedFact(
            entity="Project Boreal",
            entity_type="project",
            attribute="backend_framework",
            value="FastAPI",
        ),
        source_name="Boreal Spec",
    )
    ms.ingest_structured_fact(
        ExtractedFact(
            entity="Project Boreal frontend team",
            entity_type="team",
            attribute="developer_count",
            value="four",
        ),
        source_name="Boreal Spec",
    )

    ambiguous_resp = rs.answer_question("How many developers are in the frontend team?")
    assert ambiguous_resp["answerable"] is False

    conv_hist = [
        {
            "question": "Which programming language does Project Atlas use?",
            "response": {
                "query_intent": {"entity": "Project Atlas"},
                "memories_used": [{"entity_name": "Project Atlas"}],
            },
        }
    ]
    scoped_resp = rs.answer_question(
        "How many developers are in the frontend team?",
        conversation_history=conv_hist,
    )
    assert scoped_resp["answerable"] is True
    assert "two" in scoped_resp["answer"].lower()
    assert scoped_resp["memories_used"][0]["entity_name"] == "Project Atlas frontend team"


def test_6_and_7_start_date_eligible_while_historical_project_lead_preserved(services):
    ms = services["memory_service"]
    rs = services["retrieval_service"]
    _seed_atlas_core(ms, include_priya_lead=False)

    # Add historical -> current project lead progression
    ms.ingest_text(
        "Rahul is the project lead of Project Atlas.",
        observed_at="2026-01-05T10:00:00Z",
        reference_date="2026-01-05",
        source_name="Jan Roster",
    )
    ms.ingest_text(
        "On March 1, Project Atlas is now led by Priya.",
        observed_at="2026-03-02T10:00:00Z",
        reference_date="2026-03-02",
        source_name="Mar Roster",
    )

    # 6. Start date query must succeed from ACTIVE start_date record
    start_resp = rs.answer_question("When was Project Atlas started?")
    assert start_resp["answerable"] is True
    assert "2026-01" in start_resp["answer"] or "January 2026" in start_resp["answer"]

    # Explicit historical as_of before start_date still respects temporal bounds
    before_start = rs.answer_question("When was Project Atlas started?", as_of="2025-12-01")
    # Note: start_date without valid_from is undated; when valid_from is set, as_of filters strictly.
    ms.ingest_structured_fact(
        ExtractedFact(
            entity="Project Vega",
            entity_type="project",
            attribute="start_date",
            value="2026-01",
            valid_from="2026-01-01",
        ),
        source_name="Vega Charter",
    )
    assert rs.answer_question("When was Project Vega started?")["answerable"] is True
    assert rs.answer_question("When was Project Vega started?", as_of="2025-12-01")["answerable"] is False

    # 7. Historical leadership query MUST still return historical Rahul (not current Priya)
    orig_lead = rs.answer_question("Who was the original project lead of Project Atlas?")
    assert orig_lead["answerable"] is True
    assert "Rahul" in orig_lead["answer"]
    assert "Priya" not in orig_lead["answer"]
    assert all(m["status"] == MemoryStatus.HISTORICAL.value for m in orig_lead["memories_used"])


def test_8_and_9_cloud_region_abstains_and_ambiguous_pronouns_abstain(services):
    ms = services["memory_service"]
    rs = services["retrieval_service"]
    _seed_atlas_core(ms)

    # 8. No cloud_region stored -> strict abstention
    region_resp = rs.answer_question("Which cloud region hosts Project Atlas?")
    assert region_resp["answerable"] is False
    assert region_resp["evidence_memory_ids"] == []
    assert region_resp["confidence"] == 0.0

    # 9. Ambiguous conversation turn referencing two projects -> pronoun "it" must abstain
    ambiguous_history = [
        {
            "question": "Compare Project Atlas and Project Orion.",
            "response": {
                "query_intent": {"entity": None},
                "memories_used": [
                    {"entity_name": "Project Atlas"},
                    {"entity_name": "Project Orion"},
                ],
            },
        }
    ]
    amb_pronoun = rs.answer_question(
        "Which backend framework does it use?",
        conversation_history=ambiguous_history,
    )
    assert amb_pronoun["answerable"] is False
    assert amb_pronoun["evidence_memory_ids"] == []

    # Gender pronoun "he" must not bind to a project entity
    wrong_type_pronoun = rs.answer_question(
        "Who does he report to?",
        conversation_history=[
            {
                "question": "Which programming language does Project Atlas use?",
                "response": {
                    "query_intent": {"entity": "Project Atlas"},
                    "memories_used": [{"entity_name": "Project Atlas"}],
                },
            }
        ],
    )
    assert wrong_type_pronoun["answerable"] is False


def test_10_production_and_staging_context_isolation_preserved(services):
    ms = services["memory_service"]
    rs = services["retrieval_service"]

    ms.ingest_text("Project Atlas uses PostgreSQL in production.", source_name="Prod Runbook")
    ms.ingest_text("Project Atlas uses SQLite in staging.", source_name="Staging Runbook")

    prod = rs.answer_question("Which database does Project Atlas use in production?", context="production")
    assert prod["answerable"] is True
    assert "PostgreSQL" in prod["answer"]
    assert "SQLite" not in prod["answer"]

    staging = rs.answer_question("Which database does Project Atlas use in staging?", context="staging")
    assert staging["answerable"] is True
    assert "SQLite" in staging["answer"]
    assert "PostgreSQL" not in staging["answer"]
