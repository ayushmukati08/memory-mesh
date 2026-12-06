"""Regression tests for relational entity attribution, normalization, and conflict accuracy."""

from __future__ import annotations

import json
from types import SimpleNamespace
from unittest.mock import MagicMock

from backend.core.fact_extractor import FactExtractor
from backend.models.conflict import ConflictResolutionRequest, ConflictStatus
from backend.models.memory import ConflictRelation, ExtractedFact, MemoryRecord, MemoryStatus, ResolutionAction
from backend.providers.gemini_provider import GeminiProvider


def test_relational_word_order_variants_normalize_identically():
    extractor = FactExtractor(GeminiProvider(api_key=""))

    variants = [
        "Elena Vance is the lead of Initiative Kestrel.",
        "Elena Vance is the project lead of Initiative Kestrel.",
        "Elena Vance leads Initiative Kestrel.",
        "Initiative Kestrel is led by Elena Vance.",
        "The lead of Initiative Kestrel is Elena Vance.",
        "The project lead for Initiative Kestrel is Elena Vance.",
    ]

    for sentence in variants:
        res = extractor.extract(sentence)
        assert len(res.facts) == 1, f"Expected 1 fact for {sentence!r}, got {res.facts}"
        fact = res.facts[0]
        assert fact.entity == "Initiative Kestrel"
        assert fact.attribute == "project_lead"
        assert fact.value == "Elena Vance"


def test_mocked_gemini_split_role_and_project_consolidates_without_role_conflict(services):
    provider = services["provider"]
    ms = services["memory_service"]
    repo = services["repo"]

    mock_client = MagicMock()
    mock_client.interactions.create.side_effect = [
        SimpleNamespace(
            output_text=json.dumps(
                {
                    "facts": [
                        {
                            "entity": "alex",
                            "entity_type": "person",
                            "attribute": "role",
                            "value": "lead",
                            "context": "general",
                            "raw_clause": "alex is the lead of project boreal.",
                        },
                        {
                            "entity": "alex",
                            "entity_type": "person",
                            "attribute": "project",
                            "value": "boreal",
                            "context": "general",
                            "raw_clause": "alex is the lead of project boreal.",
                        },
                    ]
                }
            )
        ),
        SimpleNamespace(
            output_text=json.dumps(
                {
                    "facts": [
                        {
                            "entity": "alex",
                            "entity_type": "person",
                            "attribute": "role",
                            "value": "project lead",
                            "context": "general",
                            "raw_clause": "alex is the project lead of project boreal",
                        },
                        {
                            "entity": "alex",
                            "entity_type": "person",
                            "attribute": "project",
                            "value": "project boreal",
                            "context": "general",
                            "raw_clause": "alex is the project lead of project boreal",
                        },
                    ]
                }
            )
        ),
        SimpleNamespace(
            output_text=json.dumps(
                {
                    "facts": [
                        {
                            "entity": "alex",
                            "entity_type": "person",
                            "attribute": "leads",
                            "value": "Project Boreal",
                            "context": "general",
                            "raw_clause": "alex leads Project Boreal",
                        }
                    ]
                }
            )
        ),
    ]
    provider._client = mock_client

    r1 = ms.ingest_text("alex is the lead of project boreal.")
    assert r1["action"] == ResolutionAction.ADD.value
    assert len(r1["extracted_facts"]) == 1
    assert r1["extracted_facts"][0]["entity"].lower() == "project boreal"
    assert r1["extracted_facts"][0]["attribute"] == "project_lead"
    assert r1["extracted_facts"][0]["value"].lower() == "alex"

    r2 = ms.ingest_text("alex is the project lead of project boreal")
    assert r2["action"] == ResolutionAction.COEXIST.value
    assert len(repo.list_conflicts()) == 0

    r3 = ms.ingest_text("alex leads Project Boreal")
    assert r3["action"] == ResolutionAction.COEXIST.value
    assert len(repo.list_conflicts()) == 0


def test_reproduction_sequence_paragraph_multi_project_duplicate_and_conflict(services):
    ms = services["memory_service"]
    rs = services["retrieval_service"]
    repo = services["repo"]

    # First ingestion: multi-sentence paragraph
    r1 = ms.ingest_text(
        "Project Atlas uses Python as its primary programming language. "
        "It uses PostgreSQL as its database. The backend framework is Flask. "
        "The project was started in January 2026. Rahul is the project lead. "
        "The team deployed it on AWS in March 2026."
    )
    assert len(r1["extracted_facts"]) == 6
    fact_triples = {(f["entity"], f["attribute"], f["value"]) for f in r1["extracted_facts"]}
    assert ("Project Atlas", "primary_programming_language", "Python") in fact_triples
    assert ("Project Atlas", "database", "PostgreSQL") in fact_triples
    assert ("Project Atlas", "backend_framework", "Flask") in fact_triples
    assert ("Project Atlas", "start_date", "2026-01") in fact_triples
    assert ("Project Atlas", "project_lead", "Rahul") in fact_triples
    assert ("Project Atlas", "deployment_platform", "AWS") in fact_triples

    # Second ingestion: Rahul leads Project Orion -> coexists independently
    r2 = ms.ingest_text("Rahul is the lead of Project Orion.")
    assert r2["action"] == ResolutionAction.ADD.value
    assert r2["entity_name"] == "Project Orion"
    assert r2["extracted_facts"][0]["attribute"] == "project_lead"
    assert r2["extracted_facts"][0]["value"] == "Rahul"
    assert len(repo.list_conflicts()) == 0

    # Third ingestion: equivalent phrasing -> duplicate corroboration, zero conflicts
    r3 = ms.ingest_text("Rahul is the project lead of Project Orion.")
    assert r3["action"] == ResolutionAction.COEXIST.value
    assert len(repo.list_conflicts()) == 0

    # Changing Project Atlas's lead to Priya -> flags genuine conflict on Project Atlas only
    r4 = ms.ingest_text("Priya is the lead of Project Atlas.")
    assert r4["action"] == ResolutionAction.FLAG.value
    conflicts = repo.list_conflicts(status=ConflictStatus.UNRESOLVED.value)
    assert len(conflicts) == 1
    mem_a = repo.get_memory(conflicts[0].memory_a_id)
    mem_b = repo.get_memory(conflicts[0].memory_b_id)
    assert mem_a.entity_name == "Project Atlas" and mem_a.attribute == "project_lead" and mem_a.value == "Rahul"
    assert mem_b.entity_name == "Project Atlas" and mem_b.attribute == "project_lead" and mem_b.value == "Priya"

    # Project Orion remains ACTIVE with Rahul
    orion_resp = rs.answer_question("Who is the lead of Project Orion?")
    assert orion_resp["answerable"] is True
    assert "Rahul" in orion_resp["answer"]
    assert all(m["status"] == MemoryStatus.ACTIVE.value for m in orion_resp["memories_used"])


def test_dynamic_matrix_coexist_duplicate_conflict_and_isolation(services):
    ms = services["memory_service"]
    repo = services["repo"]
    rs = services["retrieval_service"]

    proj_a = "Initiative Nebula-7"
    proj_b = "Platform Quasar-9"
    lead_1 = "Jordan Patel"
    lead_2 = "Nadia Kim"

    # 1. Proj A lead = lead_1
    a1 = ms.ingest_text(f"{lead_1} is the lead of {proj_a}.", observed_at="2026-01-10T00:00:00Z")
    assert a1["action"] == ResolutionAction.ADD.value

    # 2. Proj B lead = lead_1 (same person leads multiple projects) -> COEXIST (independent entities)
    b1 = ms.ingest_text(f"{lead_1} leads {proj_b}.", observed_at="2026-01-11T00:00:00Z")
    assert b1["action"] == ResolutionAction.ADD.value
    assert len(repo.list_conflicts()) == 0

    # 3. Proj B duplicate expressed differently -> COEXIST corroboration, no conflict
    b_dup = ms.ingest_text(f"The project lead of {proj_b} is {lead_1}.", observed_at="2026-01-12T00:00:00Z")
    assert b_dup["action"] == ResolutionAction.COEXIST.value
    assert len(repo.list_conflicts()) == 0

    # 4. Proj A duplicate expressed passively -> COEXIST corroboration, no conflict
    a_dup = ms.ingest_text(f"{proj_a} is led by {lead_1}.", observed_at="2026-01-13T00:00:00Z")
    assert a_dup["action"] == ResolutionAction.COEXIST.value
    assert len(repo.list_conflicts()) == 0

    # 5. Another unrelated project with lead_2 coexists cleanly
    proj_c = "System Horizon-3"
    c1 = ms.ingest_text(f"{lead_2} is the project lead of {proj_c}.")
    assert c1["action"] == ResolutionAction.ADD.value
    assert len(repo.list_conflicts()) == 0

    # 6. Incompatible lead for Proj A -> CONFLICT on Proj A only; Proj B & Proj C unchanged
    a_conflict = ms.ingest_text(f"{lead_2} is the lead of {proj_a}.", observed_at="2026-02-01T00:00:00Z")
    assert a_conflict["action"] == ResolutionAction.FLAG.value
    unresolved = repo.list_conflicts(status=ConflictStatus.UNRESOLVED.value)
    assert len(unresolved) >= 1
    assert all(repo.get_memory(c.memory_a_id).entity_name == proj_a for c in unresolved)
    assert all(repo.get_memory(c.memory_b_id).entity_name == proj_a for c in unresolved)

    # Resolving Proj A conflicts does NOT affect Proj B or Proj C
    for conf in unresolved:
        ms.resolve_conflict(
            conf.id,
            ConflictResolutionRequest(resolution="keep_b", explanation="Verified handover."),
        )
    q_a = rs.answer_question(f"Who leads {proj_a}?")
    q_b = rs.answer_question(f"Who is the lead of {proj_b}?")
    assert lead_2 in q_a["answer"]
    assert lead_1 in q_b["answer"]

    # Now updating Proj B explicitly via temporal transition preserves Proj A and Proj B history
    b_upd = ms.ingest_text(
        f"On March 1, {proj_b} is now led by {lead_2}.",
        observed_at="2026-03-02T00:00:00Z",
        reference_date="2026-03-02",
    )
    assert b_upd["action"] == ResolutionAction.UPDATE.value
    assert repo.get_memory(b1["memory_id"]).status == MemoryStatus.HISTORICAL
    assert repo.get_memory(b_upd["memory_id"]).status == MemoryStatus.ACTIVE
    assert lead_2 in rs.answer_question(f"Who leads {proj_b}?")["answer"]
    # Proj A unchanged
    assert lead_2 in rs.answer_question(f"Who leads {proj_a}?")["answer"]


def test_contradiction_detector_enforces_entity_and_non_overlapping_intervals(services):
    cd = services["memory_service"].contradiction_detector

    other_entity_mem = MemoryRecord(
        id="m-other",
        entity_id="ent-other",
        entity_name="Project Vega",
        attribute="project_lead",
        value="Rahul",
        context="general",
        observed_at="2026-01-01T00:00:00Z",
        recorded_at="2026-01-01T00:00:00Z",
        status=MemoryStatus.ACTIVE,
        source_id="src-1",
    )
    closed_interval_mem = MemoryRecord(
        id="m-closed",
        entity_id="ent-target",
        entity_name="Project Lyra",
        attribute="project_lead",
        value="Rahul",
        context="general",
        valid_from="2026-01-01",
        valid_to="2026-03-01",
        observed_at="2026-01-01T00:00:00Z",
        recorded_at="2026-01-01T00:00:00Z",
        status=MemoryStatus.ACTIVE,
        source_id="src-2",
    )

    incoming = ExtractedFact(
        entity="Project Lyra",
        entity_type="project",
        attribute="project_lead",
        value="Priya",
        context="general",
        valid_from="2026-03-01",
    )

    # Cross-entity candidate ignored; non-overlapping candidate produces CONTEXT_DIFFERENCE (coexist)
    comparisons = cd.compare_with_candidates(incoming, [other_entity_mem, closed_interval_mem])
    assert len(comparisons) == 1
    assert comparisons[0].existing_memory.id == "m-closed"
    assert comparisons[0].relation == ConflictRelation.CONTEXT_DIFFERENCE
    assert comparisons[0].can_coexist is True
