"""Tests for additive chat schema migration, persistent conversations, and CRUD routes."""

from __future__ import annotations

import shutil
import sqlite3

from backend.app import create_app
from backend.storage.database import Database


def test_conversation_crud_auto_title_and_full_evidence_persistence(tmp_path):
    db_path = tmp_path / "chat_persist.db"
    faiss_dir = tmp_path / "faiss"
    app = create_app(
        config_overrides={
            "database_url": f"sqlite:///{db_path}",
            "faiss_index_path": str(faiss_dir),
            "gemini_api_key": "",
        },
        use_transformer_embeddings=False,
    )
    app.config["TESTING"] = True
    client = app.test_client()

    # Seed knowledge
    ing = client.post(
        "/api/memories",
        json={"content": "Server A uses PostgreSQL.", "source_name": "Infra Doc"},
    )
    assert ing.status_code == 201
    mem_id = ing.get_json()["memory_id"]
    src_id = ing.get_json()["source_id"]

    # Create untitled conversation
    c1 = client.post("/api/conversations", json={})
    assert c1.status_code == 201
    conv_id = c1.get_json()["conversation"]["id"]
    assert c1.get_json()["conversation"]["title"] == "New Conversation"
    assert c1.get_json()["conversation"]["message_count"] == 0

    # Ask first question inside conversation -> auto-titles and persists full grounded response
    m1 = client.post(
        f"/api/conversations/{conv_id}/messages",
        json={"question": "Which database does Server A currently use?"},
    )
    assert m1.status_code == 201
    body1 = m1.get_json()
    assert body1["conversation"]["title"] == "Which database does Server A currently use"
    assert body1["conversation"]["message_count"] == 1
    msg1 = body1["message"]
    assert msg1["answerable"] is True
    assert "PostgreSQL" in msg1["answer"]
    assert msg1["response"]["evidence_memory_ids"] == [mem_id]
    assert msg1["response"]["sources"][0]["source_id"] == src_id
    assert msg1["response"]["memories_used"][0]["value"] == "PostgreSQL"
    assert msg1["created_at"]

    # Ask second question -> keeps auto-title, appends chronologically
    m2 = client.post(
        f"/api/conversations/{conv_id}/messages",
        json={"question": "What cloud region does Server A use?"},
    )
    assert m2.status_code == 201
    assert m2.get_json()["conversation"]["title"] == "Which database does Server A currently use"
    assert m2.get_json()["message"]["answerable"] is False

    # Rename conversation
    ren = client.patch(f"/api/conversations/{conv_id}", json={"title": "Server A Audit"})
    assert ren.status_code == 200
    assert ren.get_json()["conversation"]["title"] == "Server A Audit"

    # Third turn preserves explicit custom title
    m3 = client.post(
        f"/api/conversations/{conv_id}/messages",
        json={"question": "Which database does Server A use?"},
    )
    assert m3.status_code == 201
    assert m3.get_json()["conversation"]["title"] == "Server A Audit"

    # Knowledge tables must remain unpolluted by chat messages
    analytics = client.get("/api/analytics").get_json()
    assert analytics["total_memories"] == 1
    assert analytics["total_sources"] == 1
    assert analytics["total_entities"] == 1

    # Simulate backend restart / browser refresh using a brand-new app instance on same SQLite file
    app.extensions["memorymesh"]["db"].close()
    app2 = create_app(
        config_overrides={
            "database_url": f"sqlite:///{db_path}",
            "faiss_index_path": str(faiss_dir),
            "gemini_api_key": "",
        },
        use_transformer_embeddings=False,
    )
    app2.config["TESTING"] = True
    client2 = app2.test_client()

    listed = client2.get("/api/conversations")
    assert listed.status_code == 200
    assert listed.get_json()["count"] == 1
    assert listed.get_json()["conversations"][0]["title"] == "Server A Audit"
    assert listed.get_json()["conversations"][0]["message_count"] == 3

    loaded = client2.get(f"/api/conversations/{conv_id}")
    assert loaded.status_code == 200
    msgs = loaded.get_json()["messages"]
    assert len(msgs) == 3
    assert msgs[0]["response"]["evidence_memory_ids"] == [mem_id]
    assert msgs[1]["answerable"] is False

    # Backward compatibility: stateless POST /api/query still works
    stateless = client2.post("/api/query", json={"question": "Which database does Server A use?"})
    assert stateless.status_code == 200
    assert "PostgreSQL" in stateless.get_json()["answer"]

    # Create second conversation, verify deletion only removes target conversation & messages
    c2 = client2.post("/api/conversations", json={"title": "Keep Me"})
    conv2_id = c2.get_json()["conversation"]["id"]
    client2.post(f"/api/conversations/{conv2_id}/messages", json={"question": "Which database does Server A use?"})

    deleted = client2.delete(f"/api/conversations/{conv_id}")
    assert deleted.status_code == 200
    assert deleted.get_json()["deleted"] is True

    assert client2.get(f"/api/conversations/{conv_id}").status_code == 404
    remaining = client2.get("/api/conversations").get_json()
    assert remaining["count"] == 1
    assert remaining["conversations"][0]["id"] == conv2_id
    # Ingested memory remains completely intact after deleting conversation
    assert client2.get("/api/analytics").get_json()["total_memories"] == 1
    app2.extensions["memorymesh"]["db"].close()


def test_chat_error_handling_and_failed_query_does_not_persist(client, services, monkeypatch):
    # Invalid create / rename payloads
    assert client.post("/api/conversations", json={"title": 123}).status_code == 400
    assert client.post("/api/conversations", json=[1, 2]).status_code == 400

    c_resp = client.post("/api/conversations", json={"title": "Test Thread"})
    conv_id = c_resp.get_json()["conversation"]["id"]

    assert client.patch(f"/api/conversations/{conv_id}", json={"title": "   "}).status_code == 400
    assert client.patch(f"/api/conversations/{conv_id}", json={"title": 999}).status_code == 400
    assert client.patch("/api/conversations/missing-id", json={"title": "Updated"}).status_code == 404
    assert client.delete("/api/conversations/missing-id").status_code == 404
    assert client.get("/api/conversations/missing-id").status_code == 404

    # Invalid message payloads
    assert client.post("/api/conversations/missing-id/messages", json={"question": "Hello"}).status_code == 404
    assert client.post(f"/api/conversations/{conv_id}/messages", json={"question": ""}).status_code == 400
    assert client.post(f"/api/conversations/{conv_id}/messages", json={"question": 123}).status_code == 400
    assert client.post(f"/api/conversations/{conv_id}/messages", json={"question": "Hi", "as_of": "2026-02-30"}).status_code == 400
    assert client.post(f"/api/conversations/{conv_id}/messages", json={"question": "Hi", "context": 99}).status_code == 400

    # Retrieval failure sanitizes secret and does NOT save broken message row
    secret = "AIzaChatPersistenceSecret999"
    services["config"].gemini_api_key = secret

    def boom(*args, **kwargs):
        raise RuntimeError(f"upstream failed key={secret}")

    monkeypatch.setattr(services["retrieval_service"], "answer_question", boom)
    err_resp = client.post(f"/api/conversations/{conv_id}/messages", json={"question": "What DB?"})
    assert err_resp.status_code == 500
    assert err_resp.is_json
    assert secret not in err_resp.get_json()["error"]
    assert client.get(f"/api/conversations/{conv_id}").get_json()["messages"] == []


def test_additive_migration_preserves_existing_sqlite_records(tmp_path):
    legacy_db = tmp_path / "legacy_copy.db"
    # Create legacy-like database without chat_* tables
    conn = sqlite3.connect(legacy_db)
    conn.executescript(
        """
        CREATE TABLE entities (id TEXT PRIMARY KEY, canonical_name TEXT NOT NULL, entity_type TEXT NOT NULL, aliases TEXT NOT NULL, created_at TEXT NOT NULL);
        CREATE TABLE sources (id TEXT PRIMARY KEY, source_type TEXT NOT NULL, source_name TEXT NOT NULL, original_content TEXT NOT NULL, source_timestamp TEXT NOT NULL, reliability_metadata TEXT NOT NULL);
        CREATE TABLE memories (id TEXT PRIMARY KEY, entity_id TEXT NOT NULL, attribute TEXT NOT NULL, value TEXT NOT NULL, context TEXT NOT NULL, valid_from TEXT, valid_to TEXT, observed_at TEXT NOT NULL, recorded_at TEXT NOT NULL, confidence_score REAL NOT NULL, status TEXT NOT NULL, source_id TEXT NOT NULL, confidence_breakdown TEXT);
        INSERT INTO entities VALUES ('e1', 'Project Atlas', 'project', '[]', '2026-01-01T00:00:00Z');
        INSERT INTO sources VALUES ('s1', 'user_input', 'Seed', 'Project Atlas uses Python.', '2026-01-01T00:00:00Z', '{}');
        INSERT INTO memories VALUES ('m1', 'e1', 'primary_programming_language', 'Python', 'general', NULL, NULL, '2026-01-01T00:00:00Z', '2026-01-01T00:00:00Z', 0.9, 'ACTIVE', 's1', '{}');
        """
    )
    conn.close()

    # Copy and run Database initialization
    migrated_copy = tmp_path / "migrated.db"
    shutil.copy2(legacy_db, migrated_copy)
    db = Database(str(migrated_copy))
    try:
        with db.connection() as c:
            mem_row = c.execute("SELECT id, value, status FROM memories WHERE id = 'm1'").fetchone()
            assert tuple(mem_row) == ("m1", "Python", "ACTIVE")
            tables = {
                r[0]
                for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
            }
            assert {"chat_conversations", "chat_messages"}.issubset(tables)
    finally:
        db.close()
