"""Tests for hybrid retrieval, context filtering, and honest abstention."""

from __future__ import annotations


def test_context_aware_retrieval_separates_contexts(services):
    ms = services["memory_service"]
    rs = services["retrieval_service"]

    ms.ingest_text("Server A uses Python 3.12 in production.")
    ms.ingest_text("Server A uses Python 3.11 in development.")

    prod_resp = rs.answer_question("What Python version does Server A use in production?", context="production")
    assert "3.12" in prod_resp["answer"]
    assert prod_resp["memories_used"][0]["context"] == "production"

    dev_resp = rs.answer_question("What Python version does Server A use in development?", context="development")
    assert "3.11" in dev_resp["answer"]
    assert dev_resp["memories_used"][0]["context"] == "development"


def test_honest_abstention_on_unknown_entity(services):
    rs = services["retrieval_service"]
    resp = rs.answer_question("What database does NonExistentServer99 use?")
    assert resp["memories_used"] == []
    assert resp["confidence"] == 0.0
    assert "could not find" in resp["answer"].lower()


def test_conflict_warning_surfaced_in_query(services):
    ms = services["memory_service"]
    rs = services["retrieval_service"]

    ms.ingest_text("Server B is deployed in Mumbai.")
    ms.ingest_text("Server B is deployed in Delhi.")

    resp = rs.answer_question("Where is Server B deployed?")
    assert len(resp["conflicts"]) == 1
    assert resp["uncertainty_warnings"]
