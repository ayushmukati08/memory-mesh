"""Query, conflict management, and analytics routes."""

from __future__ import annotations

import logging

from flask import Blueprint, current_app, jsonify, request
from pydantic import ValidationError

from backend.api.validation import parse_json_object, parse_query_request_fields
from backend.models.conflict import ConflictResolutionRequest, ConflictStatus
from backend.providers.gemini_provider import _sanitize_error_message

logger = logging.getLogger(__name__)
query_bp = Blueprint("query_bp", __name__)


@query_bp.route("/api/query", methods=["POST"])
def query_memory():
    services = current_app.extensions["memorymesh"]
    retrieval_service = services["retrieval_service"]

    try:
        question, as_of, context = parse_query_request_fields(request)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    try:
        result = retrieval_service.answer_question(
            question=question,
            as_of=as_of,
            context=context,
        )
        return jsonify(result), 200
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    except Exception as exc:
        logger.exception("Unexpected error handling /api/query")
        config = services.get("config")
        secret = config.gemini_api_key if config is not None else ""
        return jsonify({"error": f"Query processing failed: {_sanitize_error_message(exc, secret)}"}), 500


@query_bp.route("/api/conflicts", methods=["GET"])
def list_conflicts():
    services = current_app.extensions["memorymesh"]
    repo = services["repo"]

    status_filter = request.args.get("status", ConflictStatus.UNRESOLVED.value)
    if status_filter.lower() == "all":
        conflicts = repo.list_conflicts()
    else:
        conflicts = repo.list_conflicts(status=status_filter)

    enriched = []
    for c in conflicts:
        mem_a = repo.get_memory(c.memory_a_id)
        mem_b = repo.get_memory(c.memory_b_id)
        src_a = repo.get_source(mem_a.source_id) if mem_a else None
        src_b = repo.get_source(mem_b.source_id) if mem_b else None
        enriched.append(
            {
                **c.model_dump(),
                "memory_a": mem_a.model_dump() if mem_a else None,
                "memory_b": mem_b.model_dump() if mem_b else None,
                "source_a": src_a.model_dump() if src_a else None,
                "source_b": src_b.model_dump() if src_b else None,
            }
        )
    return jsonify({"conflicts": enriched, "count": len(enriched)}), 200


@query_bp.route("/api/conflicts/<conflict_id>/resolve", methods=["POST"])
def resolve_conflict(conflict_id: str):
    services = current_app.extensions["memorymesh"]
    memory_service = services["memory_service"]

    try:
        payload = parse_json_object(request)
        req = ConflictResolutionRequest.model_validate(payload)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    except ValidationError as exc:
        return jsonify({"error": exc.errors()}), 400

    try:
        res = memory_service.resolve_conflict(conflict_id, req)
        return jsonify(res), 200
    except ValueError as exc:
        code = 404 if "not found" in str(exc).lower() else 400
        return jsonify({"error": str(exc)}), code


@query_bp.route("/api/analytics", methods=["GET"])
def get_analytics():
    services = current_app.extensions["memorymesh"]
    repo = services["repo"]
    return jsonify(repo.get_analytics()), 200
