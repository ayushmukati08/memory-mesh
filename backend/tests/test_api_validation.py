"""Regression tests for API input validation, date validation, alias collisions, and JSON errors."""

from __future__ import annotations

import io

from backend.core.temporal_engine import parse_datetime_utc, parse_query_time_range


def test_temporal_parsers_handle_invalid_calendar_dates_safely():
    for bad in ("2026-02-30", "2026-13-01", "2026-99", "February 30", "30 February", "not-a-date", "9999"):
        if bad != "9999":
            assert parse_datetime_utc(bad) is None
        assert parse_query_time_range(bad) is None


def test_list_memories_rejects_invalid_date_filters_with_400(client):
    r = client.post("/api/memories", json={"content": "Server A uses Redis.", "observed_at": "2026-01-15T00:00:00Z"})
    assert r.status_code == 201

    for bad_date in ("2026-02-30", "2026-13-01", "2026-99", "February 30", "not-a-date"):
        resp = client.get(f"/api/memories?date={bad_date}")
        assert resp.status_code == 400
        assert resp.is_json
        assert "error" in resp.get_json()

    valid_resp = client.get("/api/memories?date=2026-01")
    assert valid_resp.status_code == 200
    assert valid_resp.get_json()["count"] == 1


def test_create_memory_rejects_non_string_and_invalid_fields_with_400(client):
    bad_payloads = [
        {"content": 123},
        {"content": ["Server A uses Redis."]},
        {"content": "Server A uses Redis.", "source_type": 123},
        {"content": "Server A uses Redis.", "source_name": 456},
        {"content": "Server A uses Redis.", "observed_at": 20260101},
        {"content": "Server A uses Redis.", "observed_at": "2026-02-30"},
        {"content": "Server A uses Redis.", "observed_at": "not-a-date"},
        {"content": "Server A uses Redis.", "reliability_metadata": ["bad"]},
    ]
    for payload in bad_payloads:
        resp = client.post("/api/memories", json=payload)
        assert resp.status_code == 400, f"Expected 400 for payload={payload}, got {resp.status_code}"
        assert resp.is_json
        assert isinstance(resp.get_json()["error"], str)

    bad_list_body = client.post("/api/memories", json=["not", "an", "object"])
    assert bad_list_body.status_code == 400
    assert bad_list_body.is_json

    bad_json_body = client.post("/api/memories", data="{broken json", content_type="application/json")
    assert bad_json_body.status_code == 400
    assert bad_json_body.is_json


def test_multipart_upload_passes_and_validates_observed_at(client):
    bad_resp = client.post(
        "/api/memories",
        data={"file": (io.BytesIO(b"Server C uses Go."), "notes.txt"), "observed_at": "2026-02-30"},
        content_type="multipart/form-data",
    )
    assert bad_resp.status_code == 400
    assert bad_resp.is_json

    good_resp = client.post(
        "/api/memories",
        data={
            "file": (io.BytesIO(b"Server C uses Go."), "notes.txt"),
            "source_type": "document",
            "source_name": "notes.txt",
            "observed_at": "2026-02-15",
        },
        content_type="multipart/form-data",
    )
    assert good_resp.status_code == 201
    detail = client.get(f"/api/memories/{good_resp.get_json()['memory_id']}").get_json()
    assert detail["memory"]["observed_at"] == "2026-02-15"


def test_query_endpoint_rejects_non_string_and_invalid_inputs_with_400(client):
    for payload in (
        {"question": 123},
        {"question": "What does Server A use?", "context": 123},
        {"question": "What does Server A use?", "as_of": 20260101},
        {"question": "What does Server A use?", "as_of": "2026-02-30"},
        {"question": "What does Server A use?", "as_of": "not-a-date"},
    ):
        resp = client.post("/api/query", json=payload)
        assert resp.status_code == 400, f"Expected 400 for payload={payload}, got {resp.status_code}"
        assert resp.is_json
        assert "error" in resp.get_json()


def test_entity_alias_validation_and_cross_entity_collision_returns_409(client):
    r1 = client.post("/api/memories", json={"content": "Server A uses PostgreSQL."})
    r2 = client.post("/api/memories", json={"content": "Server B uses MySQL."})
    assert r1.status_code == 201
    assert r2.status_code == 201
    id_a = r1.get_json()["entity_id"]
    id_b = r2.get_json()["entity_id"]

    # Non-string or missing alias rejected with 400
    bad_type = client.post(f"/api/entities/{id_b}/aliases", json={"alias": 999})
    assert bad_type.status_code == 400
    assert bad_type.is_json

    empty_alias = client.post(f"/api/entities/{id_b}/aliases", json={"alias": "   "})
    assert empty_alias.status_code == 400
    assert empty_alias.is_json

    # Unknown entity returns 404
    missing_ent = client.post("/api/entities/does-not-exist/aliases", json={"alias": "Valid Alias"})
    assert missing_ent.status_code == 404
    assert missing_ent.is_json

    # Valid unique alias succeeds and resolves in queries
    ok = client.post(f"/api/entities/{id_b}/aliases", json={"alias": "Srv-B-Prod"})
    assert ok.status_code == 200
    assert "Srv-B-Prod" in ok.get_json()["entity"]["aliases"]

    q = client.post("/api/query", json={"question": "Which database does Srv-B-Prod use?"})
    assert q.status_code == 200
    assert "MySQL" in q.get_json()["answer"]

    # Colliding with another entity's canonical name (exact, case-insensitive, normalized) -> 409
    for colliding in ("Server A", "server a", "Server-A"):
        conflict = client.post(f"/api/entities/{id_b}/aliases", json={"alias": colliding})
        assert conflict.status_code == 409, f"Expected 409 for {colliding!r}, got {conflict.status_code}"
        assert conflict.is_json
        assert "error" in conflict.get_json()

    # Colliding with another entity's registered alias -> 409
    for colliding_alias in ("Srv-B-Prod", "srv b prod"):
        conflict = client.post(f"/api/entities/{id_a}/aliases", json={"alias": colliding_alias})
        assert conflict.status_code == 409
        assert conflict.is_json

    # Idempotent alias on the entity itself preserves valid behavior -> 200
    same_ent = client.post(f"/api/entities/{id_b}/aliases", json={"alias": "Server B"})
    assert same_ent.status_code == 200


def test_app_never_exposes_html_or_tracebacks_on_unexpected_errors(app):
    @app.route("/api/_test_boom", methods=["GET"])
    def _test_boom():
        raise RuntimeError("secret internal failure")

    app.config["TESTING"] = False
    client = app.test_client()

    resp = client.get("/api/_test_boom")
    assert resp.status_code == 500
    assert resp.is_json
    body = resp.get_json()
    assert body == {"error": "Internal server error."}
    assert "Traceback" not in resp.get_data(as_text=True)

    missing = client.get("/api/no-such-route")
    assert missing.status_code == 404
    assert missing.is_json
