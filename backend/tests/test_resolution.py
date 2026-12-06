"""Tests for ADD, UPDATE, COEXIST, FLAG operations and entity resolution rules."""

from __future__ import annotations

import json
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from backend.models.conflict import ConflictResolutionRequest, ConflictStatus
from backend.models.memory import ExtractedFact, MemoryStatus, ResolutionAction


def test_scenario_a_add_new_memory(services):
    ms = services["memory_service"]
    res = ms.ingest_text("Server A uses Ubuntu.")
    assert res["action"] == ResolutionAction.ADD.value
    assert res["entity_name"] == "Server A"
    assert res["extracted_facts"][0]["value"] == "Ubuntu"


def test_scenario_b_explicit_update_preserves_history(services):
    ms = services["memory_service"]
    repo = services["repo"]

    r1 = ms.ingest_text("Server A uses Python 3.10.", observed_at="2026-01-01T10:00:00+00:00", reference_date="2026-01-01")
    assert r1["action"] == ResolutionAction.ADD.value

    r2 = ms.ingest_text(
        "Server A migrated to Python 3.12 on March 1.",
        observed_at="2026-03-02T10:00:00+00:00",
        reference_date="2026-03-02",
    )
    assert r2["action"] == ResolutionAction.UPDATE.value

    old_mem = repo.get_memory(r1["memory_id"])
    new_mem = repo.get_memory(r2["memory_id"])
    assert old_mem is not None and new_mem is not None
    assert old_mem.status == MemoryStatus.HISTORICAL
    assert old_mem.value == "3.10"
    assert old_mem.valid_to == "2026-03-01"
    assert new_mem.status == MemoryStatus.ACTIVE
    assert new_mem.value == "3.12"
    assert new_mem.valid_from == "2026-03-01"


def test_scenario_c_context_dependent_coexist(services):
    ms = services["memory_service"]
    repo = services["repo"]

    r1 = ms.ingest_text("Rahul works at Google as a consultant.")
    assert r1["action"] == ResolutionAction.ADD.value

    r2 = ms.ingest_text("Rahul works at Microsoft as a full-time employee.")
    assert r2["action"] == ResolutionAction.COEXIST.value

    m1 = repo.get_memory(r1["memory_id"])
    m2 = repo.get_memory(r2["memory_id"])
    assert m1.status == MemoryStatus.ACTIVE
    assert m2.status == MemoryStatus.ACTIVE
    assert m1.context == "consultant"
    assert m2.context == "full_time"


def test_scenario_d_unresolved_contradiction_flags_conflict(services):
    ms = services["memory_service"]
    repo = services["repo"]

    r1 = ms.ingest_text("Server A is deployed in Mumbai.", source_type="user_input", source_name="Source A")
    assert r1["action"] == ResolutionAction.ADD.value

    r2 = ms.ingest_text("Server A is deployed in Delhi.", source_type="user_input", source_name="Source B")
    assert r2["action"] == ResolutionAction.FLAG.value

    conflicts = repo.list_conflicts(status=ConflictStatus.UNRESOLVED.value)
    assert len(conflicts) == 1
    assert conflicts[0].memory_a_id == r1["memory_id"]
    assert conflicts[0].memory_b_id == r2["memory_id"]

    # Manual conflict resolution
    resolved = ms.resolve_conflict(
        conflicts[0].id,
        ConflictResolutionRequest(resolution="keep_b", explanation="Verified deployment in Delhi."),
    )
    assert resolved["conflict"]["resolution_status"] == ConflictStatus.RESOLVED_KEEP_B.value
    assert repo.get_memory(r1["memory_id"]).status == MemoryStatus.HISTORICAL
    assert repo.get_memory(r2["memory_id"]).status == MemoryStatus.ACTIVE


def test_entity_alias_matching_and_no_blind_merging(services):
    er = services["entity_resolver"]
    r1 = er.resolve_or_create("Server A", entity_type="server")
    # Hyphen variant normalizes cleanly to same entity
    r2 = er.resolve_or_create("Server-A", entity_type="server")
    assert r2.entity.id == r1.entity.id

    # Ambiguous name like "Production machine A" must NOT silently merge with "Server A"
    r3 = er.resolve_or_create("Production machine A", entity_type="server")
    assert r3.entity.id != r1.entity.id
    assert r3.created is True


def test_correction_updates_without_overwriting_history(services):
    ms = services["memory_service"]
    repo = services["repo"]

    r1 = ms.ingest_text("Server A uses Python 3.10.", observed_at="2026-01-05T10:00:00Z")
    r2 = ms.ingest_text("Correction: Server A uses Python 3.11.", observed_at="2026-02-01T10:00:00Z")

    assert r2["action"] == ResolutionAction.UPDATE.value
    old_mem = repo.get_memory(r1["memory_id"])
    new_mem = repo.get_memory(r2["memory_id"])
    assert old_mem.status == MemoryStatus.HISTORICAL
    assert old_mem.value == "3.10"
    assert new_mem.status == MemoryStatus.ACTIVE
    assert new_mem.value == "3.11"


def test_historical_fact_followed_by_newer_fact_and_distinct_past_months(services):
    ms = services["memory_service"]
    repo = services["repo"]

    r_jan = ms.ingest_text("Server A used Python 3.10 in January 2025.", reference_date="2026-03-01")
    assert r_jan["action"] == ResolutionAction.ADD.value
    m_jan = repo.get_memory(r_jan["memory_id"])
    assert m_jan.status == MemoryStatus.HISTORICAL
    assert m_jan.valid_from == "2025-01-01"

    r_feb = ms.ingest_text("Server A used Python 3.11 in February 2025.", reference_date="2026-03-01")
    assert r_feb["action"] == ResolutionAction.COEXIST.value
    assert repo.get_memory(r_feb["memory_id"]).status == MemoryStatus.HISTORICAL
    assert len(repo.list_conflicts()) == 0

    r_cur = ms.ingest_text("Server A uses Python 3.12.")
    assert r_cur["action"] == ResolutionAction.ADD.value
    assert repo.get_memory(r_cur["memory_id"]).status == MemoryStatus.ACTIVE
    assert len(repo.list_conflicts()) == 0


def test_update_does_not_promote_uncertain_rumor_to_historical(services):
    ms = services["memory_service"]
    repo = services["repo"]

    r_active = ms.ingest_text("Server A uses Python 3.10.", observed_at="2026-01-01T10:00:00Z")
    r_rumor = ms.ingest_text("Maybe Server A uses Python 3.13.", observed_at="2026-02-01T10:00:00Z")
    assert r_rumor["action"] == ResolutionAction.FLAG.value
    assert repo.get_memory(r_rumor["memory_id"]).status == MemoryStatus.UNCERTAIN

    r_upd = ms.ingest_text(
        "Server A migrated to Python 3.12 on March 1.",
        observed_at="2026-03-02T10:00:00Z",
        reference_date="2026-03-02",
    )
    assert r_upd["action"] == ResolutionAction.UPDATE.value
    assert repo.get_memory(r_active["memory_id"]).status == MemoryStatus.HISTORICAL
    # Unverified rumor remains UNCERTAIN rather than being promoted to HISTORICAL
    assert repo.get_memory(r_rumor["memory_id"]).status == MemoryStatus.UNCERTAIN


def test_multi_fact_provenance_and_no_orphan_source_on_empty_extraction(services):
    ms = services["memory_service"]
    repo = services["repo"]

    # Non-factual input raises ValueError and must NOT leave an orphan source in SQLite
    with pytest.raises(ValueError):
        ms.ingest_text("What Python version does Server A use?", source_name="Question Input")
    assert len(repo.list_sources()) == 0

    # Multi-fact ingestion attaches the single source record to every extracted memory
    res = ms.ingest_text(
        "Rahul works at Google as a consultant.\nRahul works at Microsoft as a full-time employee.",
        source_type="document",
        source_name="hr_profile.txt",
    )
    assert len(res["memory_ids"]) == 2
    assert len(repo.list_sources()) == 1
    source_id = res["source_id"]
    for mid in res["memory_ids"]:
        mem = repo.get_memory(mid)
        assert mem.source_id == source_id
        assert repo.get_source(mem.source_id).source_name == "hr_profile.txt"


def test_registered_alias_prevents_duplicate_entity_during_ingestion(services):
    ms = services["memory_service"]
    repo = services["repo"]

    r1 = ms.ingest_structured_fact(
        ExtractedFact(entity="Server A", entity_type="server", attribute="python_version", value="3.12"),
        source_name="Spec 1",
    )
    repo.update_entity_aliases(r1["entity_id"], ["Compute Core"])

    r2 = ms.ingest_text("Compute Core uses Ubuntu 24.04.", source_name="Spec 2")
    assert r2["entity_id"] == r1["entity_id"]
    assert len(repo.list_entities()) == 1
    assert repo.get_memory(r2["memory_id"]).entity_name == "Server A"


def test_context_case_normalization_prevents_false_coexist(services):
    ms = services["memory_service"]
    repo = services["repo"]

    r1 = ms.ingest_structured_fact(
        ExtractedFact(entity="Server A", attribute="deployment_region", value="Mumbai", context="Production")
    )
    r2 = ms.ingest_structured_fact(
        ExtractedFact(entity="Server A", attribute="deployment_region", value="Delhi", context="production")
    )
    assert r2["action"] == ResolutionAction.FLAG.value
    assert len(repo.list_conflicts()) == 1
    assert repo.get_memory(r1["memory_id"]).context == "production"


def test_failed_multifact_ingestion_rolls_back_db_and_preserves_preexisting_memories(tmp_path, monkeypatch):
    from backend.app import create_app

    app = create_app(
        config_overrides={
            "database_url": f"sqlite:///{tmp_path / 'mesh.db'}",
            "faiss_index_path": str(tmp_path / "faiss"),
            "gemini_api_key": "",
        },
        use_transformer_embeddings=False,
    )
    try:
        svc = app.extensions["memorymesh"]
        ms = svc["memory_service"]
        repo = svc["repo"]
        vs = svc["vector_store"]
        gs = svc["graph_store"]

        initial = ms.ingest_text("Server A uses Python 3.10.", source_name="Baseline")
        m0_id = initial["memory_id"]

        orig_create_memory = repo.create_memory
        calls = {"n": 0}

        def fail_on_second_memory(*args, **kwargs):
            calls["n"] += 1
            if calls["n"] == 2:
                raise RuntimeError("simulated database failure on second fact")
            return orig_create_memory(*args, **kwargs)

        monkeypatch.setattr(repo, "create_memory", fail_on_second_memory)

        with pytest.raises(RuntimeError, match="simulated database failure"):
            ms.ingest_text(
                "Server A migrated to Python 3.12.\nServer B uses PostgreSQL.",
                source_name="Partial Batch",
            )

        # Pre-existing memory must be untouched (Fact 1's UPDATE was rolled back)
        memories = repo.list_memories()
        assert len(memories) == 1
        assert memories[0].id == m0_id
        assert memories[0].status == MemoryStatus.ACTIVE
        assert memories[0].valid_to is None
        assert memories[0].attribute == "python_version"
        assert memories[0].value == "3.10"

        # No orphaned source, partial entity, relations, or operations
        assert [e.canonical_name for e in repo.list_entities()] == ["Server A"]
        assert [s.source_name for s in repo.list_sources()] == ["Baseline"]
        assert len(repo.list_relations()) == 0
        assert len(repo.list_operations()) == 1

        # Vector store and graph store match authoritative SQLite state
        assert vs.index.ntotal == 1
        assert vs.memory_ids == [m0_id]
        saved_meta = json.loads(vs.meta_file.read_text(encoding="utf-8"))
        assert saved_meta["memory_ids"] == [m0_id]

        graph_mem_nodes = [
            nid for nid, attrs in gs.graph.nodes(data=True) if attrs.get("node_type") == "MEMORY"
        ]
        assert graph_mem_nodes == [f"memory:{m0_id}"]
    finally:
        app.extensions["memorymesh"]["db"].close()


def test_failed_vector_indexing_on_second_fact_rolls_back_and_reconciles_indexes(services, monkeypatch):
    ms = services["memory_service"]
    repo = services["repo"]
    vs = services["vector_store"]
    gs = services["graph_store"]

    baseline = ms.ingest_text("Server A uses Python 3.10.", source_name="Baseline")
    m0_id = baseline["memory_id"]

    orig_add_memory = vs.add_memory
    calls = {"n": 0}

    def fail_second_vector(memory_id: str, text: str) -> None:
        calls["n"] += 1
        if calls["n"] == 2:
            raise RuntimeError("simulated vector store failure on second fact")
        orig_add_memory(memory_id, text)

    monkeypatch.setattr(vs, "add_memory", fail_second_vector)

    with pytest.raises(RuntimeError, match="simulated vector store failure"):
        ms.ingest_text(
            "Server B uses PostgreSQL.\nServer B runs on AWS.",
            source_name="Failed Vector Batch",
        )

    assert [m.id for m in repo.list_memories()] == [m0_id]
    assert [e.canonical_name for e in repo.list_entities()] == ["Server A"]
    assert [s.source_name for s in repo.list_sources()] == ["Baseline"]
    assert vs.index.ntotal == 1
    assert vs.memory_ids == [m0_id]
    graph_mem_nodes = [
        nid for nid, attrs in gs.graph.nodes(data=True) if attrs.get("node_type") == "MEMORY"
    ]
    assert graph_mem_nodes == [f"memory:{m0_id}"]


def test_reconcile_indexes_repairs_drifted_vector_and_graph_indexes(services):
    ms = services["memory_service"]
    vs = services["vector_store"]
    gs = services["graph_store"]

    res = ms.ingest_text("Server A uses Python 3.12.")
    m0_id = res["memory_id"]

    vs.add_memory("memory-orphan", "Phantom entity attribute value")
    gs.graph.add_node("memory:memory-orphan", node_type="MEMORY", raw_id="memory-orphan")
    assert vs.index.ntotal == 2

    ms.reconcile_indexes()

    assert vs.index.ntotal == 1
    assert vs.memory_ids == [m0_id]
    assert "memory:memory-orphan" not in gs.graph
    assert f"memory:{m0_id}" in gs.graph


def test_nested_database_transactions_with_savepoints(tmp_path):
    from backend.storage.database import Database
    from backend.storage.memory_repository import MemoryRepository

    db = Database(str(tmp_path / "nested.db"))
    repo = MemoryRepository(db)
    try:
        with db.transaction():
            repo.create_entity("Entity Outer")
            try:
                with db.transaction():
                    repo.create_entity("Entity Inner")
                    raise ValueError("rollback inner savepoint only")
            except ValueError:
                pass
            repo.create_entity("Entity Outer Two")

        names = [e.canonical_name for e in repo.list_entities()]
        assert names == ["Entity Outer", "Entity Outer Two"]
    finally:
        db.close()
