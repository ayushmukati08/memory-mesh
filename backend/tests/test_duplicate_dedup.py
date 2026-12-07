"""Focused regression tests for duplicate fact consolidation, context refinement, and temporal safety."""

from __future__ import annotations

import json
from types import SimpleNamespace
from unittest.mock import MagicMock

from backend.core.fact_extractor import FactExtractor
from backend.models.conflict import ConflictStatus
from backend.models.memory import ConflictRelation, ExtractedFact, MemoryStatus, ResolutionAction
from backend.providers.gemini_provider import GeminiProvider, infer_context_from_text, normalize_attribute_name


def test_1_react_frontend_synonym_normalization_and_no_duplicate(services):
    ms = services["memory_service"]
    repo = services["repo"]
    provider = services["provider"]

    assert normalize_attribute_name("frontend") == "frontend_framework"
    assert normalize_attribute_name("frontend_framework") == "frontend_framework"
    assert normalize_attribute_name("ui framework") == "frontend_framework"
    assert infer_context_from_text("React is used for its frontend.", explicit_context="frontend", attribute="frontend_framework") == "general"

    # Simulate Gemini emitting frontend_framework+context=frontend for Statement A
    # and frontend+context=general for Statement B
    mock_client = MagicMock()
    mock_client.interactions.create.side_effect = [
        SimpleNamespace(
            output_text=json.dumps(
                {
                    "facts": [
                        {
                            "entity": "Project Atlas",
                            "entity_type": "project",
                            "attribute": "frontend_framework",
                            "value": "React",
                            "context": "frontend",
                            "raw_clause": "React is used for its frontend.",
                        }
                    ]
                }
            )
        ),
        SimpleNamespace(
            output_text=json.dumps(
                {
                    "facts": [
                        {
                            "entity": "Project Atlas",
                            "entity_type": "project",
                            "attribute": "frontend",
                            "value": "React",
                            "context": "general",
                            "raw_clause": "The frontend of Project Atlas is built using React.",
                        }
                    ]
                }
            )
        ),
    ]
    provider._client = mock_client

    r1 = ms.ingest_text("React is used for its frontend.", source_name="Architecture Note")
    assert r1["action"] == ResolutionAction.ADD.value
    assert r1["extracted_facts"][0]["attribute"] == "frontend_framework"
    assert r1["extracted_facts"][0]["context"] == "general"

    r2 = ms.ingest_text("The frontend of Project Atlas is built using React.", source_name="Kickoff Review")
    assert r2["action"] == ResolutionAction.COEXIST.value
    assert r2["memory_id"] == r1["memory_id"]
    assert len(repo.list_conflicts()) == 0

    active_fe = repo.list_memories(attribute="frontend_framework", status="ACTIVE")
    assert len(active_fe) == 1
    assert active_fe[0].value == "React"
    assert active_fe[0].context == "general"

    # Deterministic fallback also normalizes both phrasings identically
    det_extractor = FactExtractor(GeminiProvider(api_key=""))
    det_res = det_extractor.extract(
        "Project Atlas uses Python. React is used for its frontend. The frontend of Project Atlas is built using React."
    )
    fe_facts = [f for f in det_res.facts if f.value == "React"]
    assert len(fe_facts) == 2
    assert all(f.entity == "Project Atlas" and f.attribute == "frontend_framework" and f.context == "general" for f in fe_facts)


def test_2_rahul_duplicate_leadership_without_development_context_leak(services):
    ms = services["memory_service"]
    repo = services["repo"]
    provider = services["provider"]

    assert infer_context_from_text("Rahul leads the development of Project Atlas.", explicit_context="development") == "general"
    assert infer_context_from_text("Server A uses Python 3.11 in development.") == "development"

    r1 = ms.ingest_text("Rahul is the project lead of Project Atlas.", source_name="Atlas Kickoff Note")
    assert r1["action"] == ResolutionAction.ADD.value

    # Mock Gemini emitting context="development" on "Rahul leads the development of Project Atlas."
    mock_client = MagicMock()
    mock_client.interactions.create.return_value = SimpleNamespace(
        output_text=json.dumps(
            {
                "facts": [
                    {
                        "entity": "Project Atlas",
                        "entity_type": "project",
                        "attribute": "project_lead",
                        "value": "Rahul",
                        "context": "development",
                        "raw_clause": "Rahul leads the development of Project Atlas.",
                    }
                ]
            }
        )
    )
    provider._client = mock_client

    r2 = ms.ingest_text("Rahul leads the development of Project Atlas.", source_name="Team Roster")
    assert r2["action"] == ResolutionAction.COEXIST.value
    assert r2["memory_id"] == r1["memory_id"]
    assert r2["extracted_facts"][0]["context"] == "general"
    assert len(repo.list_conflicts()) == 0

    leads = repo.list_memories(attribute="project_lead")
    assert len(leads) == 1
    assert leads[0].value == "Rahul"
    assert leads[0].context == "general"

    # Deterministic fallback also resolves entity=Project Atlas and context=general
    provider._client = None
    det_fact = FactExtractor(provider).extract("Rahul leads the development of Project Atlas.").facts[0]
    assert det_fact.entity == "Project Atlas"
    assert det_fact.attribute == "project_lead"
    assert det_fact.value == "Rahul"
    assert det_fact.context == "general"


def test_3_and_4_general_postgresql_refined_to_production_while_sqlite_staging_stays_separate(services):
    ms = services["memory_service"]
    repo = services["repo"]

    r_init = ms.ingest_text("Project Atlas uses PostgreSQL.", source_name="Atlas Kickoff Note")
    assert r_init["action"] == ResolutionAction.ADD.value
    assert repo.get_memory(r_init["memory_id"]).context == "general"

    r_env = ms.ingest_text(
        "Project Atlas was started in January 2026. "
        "Its production environment uses PostgreSQL, while its staging environment uses SQLite.",
        source_name="Deployment Spec",
    )

    db_mems = repo.list_memories(attribute="database")
    assert len(db_mems) == 2
    assert len(repo.list_conflicts()) == 0

    by_ctx = {m.context: m for m in db_mems}
    assert set(by_ctx.keys()) == {"production", "staging"}
    assert by_ctx["production"].id == r_init["memory_id"]
    assert by_ctx["production"].value == "PostgreSQL"
    assert by_ctx["staging"].value == "SQLite"
    assert by_ctx["production"].status == MemoryStatus.ACTIVE
    assert by_ctx["staging"].status == MemoryStatus.ACTIVE
    assert any(r["action"] == ResolutionAction.COEXIST.value for r in r_env["results"])


def test_5_production_postgresql_and_staging_sqlite_retrieval_isolation(services):
    ms = services["memory_service"]
    rs = services["retrieval_service"]

    ms.ingest_text("Project Atlas uses PostgreSQL.", source_name="Atlas Kickoff Note")
    ms.ingest_text(
        "Project Atlas uses PostgreSQL in production.",
        source_name="Production Runbook",
    )
    ms.ingest_text(
        "Project Atlas uses SQLite in staging.",
        source_name="Staging Runbook",
    )

    prod_resp = rs.answer_question("Which database does Project Atlas use in production?", context="production")
    assert prod_resp["answerable"] is True
    assert "PostgreSQL" in prod_resp["answer"]
    assert "SQLite" not in prod_resp["answer"]
    assert len(prod_resp["memories_used"]) == 1
    assert prod_resp["memories_used"][0]["context"] == "production"

    staging_resp = rs.answer_question("Which database does Project Atlas use in staging?", context="staging")
    assert staging_resp["answerable"] is True
    assert "SQLite" in staging_resp["answer"]
    assert "PostgreSQL" not in staging_resp["answer"]
    assert len(staging_resp["memories_used"]) == 1
    assert staging_resp["memories_used"][0]["context"] == "staging"


def test_6_independent_source_provenance_for_corroborated_memories(services):
    ms = services["memory_service"]
    ps = services["provenance_service"]
    repo = services["repo"]

    r1 = ms.ingest_text(
        "React is used for Project Atlas's frontend.",
        source_type="official_report",
        source_name="Kickoff Spec",
    )
    r2 = ms.ingest_text(
        "The frontend of Project Atlas is built using React.",
        source_type="deployment_report",
        source_name="Frontend Build Report",
    )

    assert r2["action"] == ResolutionAction.COEXIST.value
    assert r2["memory_id"] == r1["memory_id"]
    assert len(repo.list_memories(attribute="frontend_framework")) == 1

    prov = ps.get_memory_provenance(r1["memory_id"])
    assert prov is not None
    assert prov["source"]["source_name"] == "Kickoff Spec"
    assert len(prov["corroborating_sources"]) == 1
    assert prov["corroborating_sources"][0]["id"] == r2["source_id"]
    assert prov["corroborating_sources"][0]["source_name"] == "Frontend Build Report"
    assert any(op["action"] == "COEXIST" and r2["source_id"] in op["explanation"] for op in prov["operations"])
    assert prov["memory"]["confidence_score"] > r1["confidence"]


def test_7_repeated_same_source_ingestion_does_not_inflate_confidence(services):
    ms = services["memory_service"]
    repo = services["repo"]

    r1 = ms.ingest_text(
        "Project Atlas uses Python as its primary programming language.",
        source_type="official_report",
        source_name="Atlas Kickoff Note",
    )
    initial_conf = repo.get_memory(r1["memory_id"]).confidence_score

    r2 = ms.ingest_text(
        "Project Atlas uses Python as its primary programming language.",
        source_type="official_report",
        source_name="Atlas Kickoff Note",
    )
    r3 = ms.ingest_text(
        "Python is the main programming language of Project Atlas.",
        source_type="official_report",
        source_name="Atlas Kickoff Note",
    )

    assert r2["action"] == ResolutionAction.COEXIST.value
    assert r3["action"] == ResolutionAction.COEXIST.value
    assert r2["memory_id"] == r1["memory_id"]
    assert r3["memory_id"] == r1["memory_id"]
    assert len(repo.list_memories(attribute="primary_programming_language")) == 1
    assert repo.get_memory(r1["memory_id"]).confidence_score == initial_conf
    assert r2["confidence"] == initial_conf
    assert r3["confidence"] == initial_conf


def test_8_historical_postgresql_preserved_after_mongodb_update(services):
    ms = services["memory_service"]
    rs = services["retrieval_service"]
    repo = services["repo"]

    r_pg = ms.ingest_text(
        "Project Atlas uses PostgreSQL in production.",
        observed_at="2026-01-10T09:00:00+00:00",
        reference_date="2026-01-10",
        source_name="Jan Spec",
    )
    r_mongo = ms.ingest_text(
        "In production, Project Atlas replaced PostgreSQL with MongoDB on 2026-04-01.",
        observed_at="2026-04-02T09:00:00+00:00",
        reference_date="2026-04-02",
        source_name="Apr Migration Log",
    )
    assert r_mongo["action"] == ResolutionAction.UPDATE.value

    old_mem = repo.get_memory(r_pg["memory_id"])
    new_mem = repo.get_memory(r_mongo["memory_id"])
    assert old_mem is not None and new_mem is not None
    assert old_mem.status == MemoryStatus.HISTORICAL
    assert old_mem.value == "PostgreSQL"
    assert old_mem.valid_to == "2026-04-01"
    assert new_mem.status == MemoryStatus.ACTIVE
    assert new_mem.value == "MongoDB"
    assert new_mem.valid_from == "2026-04-01"

    # Distinct historical statement about an earlier period must NOT be collapsed into old_mem
    r_hist_2024 = ms.ingest_structured_fact(
        ExtractedFact(
            entity="Project Atlas",
            entity_type="project",
            attribute="database",
            value="PostgreSQL",
            context="production",
            valid_from="2024-01-01",
            valid_to="2025-01-01",
            is_historical=True,
            raw_clause="PostgreSQL was used in production in 2024.",
        ),
        source_name="Legacy Archive",
    )
    assert r_hist_2024["action"] == ResolutionAction.COEXIST.value
    assert r_hist_2024["memory_id"] != old_mem.id
    assert repo.get_memory(r_hist_2024["memory_id"]).status == MemoryStatus.HISTORICAL

    cur_q = rs.answer_question("Which database does Project Atlas use in production?", context="production")
    assert cur_q["answerable"] is True
    assert "MongoDB" in cur_q["answer"]
    assert "PostgreSQL" not in cur_q["answer"]

    hist_q = rs.answer_question(
        "Which database did Project Atlas use in production in February 2026?",
        as_of="2026-02-15",
        context="production",
    )
    assert hist_q["answerable"] is True
    assert "PostgreSQL" in hist_q["answer"]


def test_9_genuine_rahul_vs_priya_conflict_detection(services):
    ms = services["memory_service"]
    repo = services["repo"]

    r1 = ms.ingest_text("Rahul is the project lead of Project Atlas.", source_name="Source A")
    r2 = ms.ingest_text("Priya is the project lead of Project Atlas.", source_name="Source B")

    assert r1["action"] == ResolutionAction.ADD.value
    assert r2["action"] == ResolutionAction.FLAG.value
    conflicts = repo.list_conflicts(status=ConflictStatus.UNRESOLVED.value)
    assert len(conflicts) == 1
    assert conflicts[0].memory_a_id == r1["memory_id"]
    assert conflicts[0].memory_b_id == r2["memory_id"]
    assert repo.get_memory(r1["memory_id"]).status == MemoryStatus.DISPUTED
    assert repo.get_memory(r2["memory_id"]).status == MemoryStatus.DISPUTED
