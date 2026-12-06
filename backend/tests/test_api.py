"""End-to-end Flask REST API tests."""

from __future__ import annotations

import io


def test_health_endpoint(client):
    resp = client.get("/api/health")
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["status"] == "ok"
    assert data["service"] == "MemoryMesh"


def test_full_api_lifecycle_and_analytics(client):
    # 1. Empty query rejected
    bad_q = client.post("/api/query", json={"question": "   "})
    assert bad_q.status_code == 400

    # 2. Add initial fact
    r1 = client.post("/api/memories", json={"content": "Server A uses Python 3.10.", "source_type": "user_input"})
    assert r1.status_code == 201
    assert r1.get_json()["action"] == "ADD"

    # 3. Update fact via file upload
    file_bytes = io.BytesIO(b"Server A migrated to Python 3.12 on March 1.")
    r2 = client.post(
        "/api/memories",
        data={"file": (file_bytes, "migration.txt"), "source_type": "document"},
        content_type="multipart/form-data",
    )
    assert r2.status_code == 201
    assert r2.get_json()["action"] == "UPDATE"

    # 4. Reject unsafe extension
    bad_file = io.BytesIO(b"binary")
    r_bad = client.post(
        "/api/memories",
        data={"file": (bad_file, "payload.exe")},
        content_type="multipart/form-data",
    )
    assert r_bad.status_code == 400

    # 5. List memories & provenance detail
    list_resp = client.get("/api/memories?entity=Server%20A")
    assert list_resp.status_code == 200
    memories = list_resp.get_json()["memories"]
    assert len(memories) == 2

    mem_id = memories[0]["id"]
    detail_resp = client.get(f"/api/memories/{mem_id}")
    assert detail_resp.status_code == 200
    assert detail_resp.get_json()["source"]["source_name"]

    # 6. Entity history & graph
    entities_resp = client.get("/api/entities")
    entity_id = entities_resp.get_json()["entities"][0]["id"]
    hist_resp = client.get(f"/api/entities/{entity_id}/history")
    assert hist_resp.status_code == 200
    assert len(hist_resp.get_json()["history"]) == 2

    graph_resp = client.get(f"/api/entities/{entity_id}/graph")
    assert graph_resp.status_code == 200
    assert len(graph_resp.get_json()["nodes"]) >= 4

    # 7. Query + analytics
    q_resp = client.post("/api/query", json={"question": "What Python version does Server A currently use?"})
    assert q_resp.status_code == 200
    assert "3.12" in q_resp.get_json()["answer"]

    analytics_resp = client.get("/api/analytics")
    assert analytics_resp.status_code == 200
    analytics = analytics_resp.get_json()
    assert analytics["total_memories"] == 2
    assert analytics["active_memories"] == 1
    assert analytics["historical_memories"] == 1
    assert analytics["memory_updates"] == 1
    assert analytics["retrieval_statistics"]["total_queries"] == 1


def test_query_endpoint_returns_structured_json_on_unexpected_exception(client, services, monkeypatch):
    secret = "AIzaUnexpectedErrorLeakCheck12345"
    services["config"].gemini_api_key = secret

    def boom(*args, **kwargs):
        raise RuntimeError(f"unexpected backend failure key={secret}")

    monkeypatch.setattr(services["retrieval_service"], "answer_question", boom)

    resp = client.post("/api/query", json={"question": "What Python version does Server A use?"})
    assert resp.status_code == 500
    assert resp.is_json
    body = resp.get_json()
    assert "error" in body
    assert "unexpected backend failure" in body["error"]
    assert secret not in body["error"]
