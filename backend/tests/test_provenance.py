"""Tests for provenance tracking, confidence scoring, and NetworkX graph integrity."""

from __future__ import annotations


def test_provenance_and_graph_tracking(services):
    ms = services["memory_service"]
    ps = services["provenance_service"]
    gs = services["graph_store"]

    r1 = ms.ingest_text(
        "Server A uses Python 3.10.",
        source_type="deployment_report",
        source_name="deploy-jan.md",
        observed_at="2026-01-01T08:00:00+00:00",
        reference_date="2026-01-01",
    )
    r2 = ms.ingest_text(
        "Server A migrated to Python 3.12 on March 1.",
        source_type="deployment_report",
        source_name="deploy-mar.md",
        observed_at="2026-03-01T09:00:00+00:00",
        reference_date="2026-03-01",
    )

    prov = ps.get_memory_provenance(r2["memory_id"])
    assert prov is not None
    assert prov["source"]["source_name"] == "deploy-mar.md"
    assert prov["source"]["source_type"] == "deployment_report"
    assert prov["memory"]["observed_at"] == "2026-03-01T09:00:00+00:00"
    assert any(op["action"] == "UPDATE" for op in prov["operations"])
    assert any(rel["relation_type"] == "SUPERSEDES" for rel in prov["relations"])

    entity_id = r1["results"][0]["entity_id"]
    subgraph = gs.get_entity_subgraph(entity_id)
    node_types = {n["node_type"] for n in subgraph["nodes"]}
    edge_types = {e["edge_type"] for e in subgraph["edges"]}
    assert {"ENTITY", "MEMORY", "SOURCE"}.issubset(node_types)
    assert {"HAS_ATTRIBUTE", "SUPPORTED_BY", "SUPERSEDES"}.issubset(edge_types)
