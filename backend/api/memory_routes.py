"""Memory ingestion, listing, provenance, and entity routes."""

from __future__ import annotations

from pathlib import Path
from flask import Blueprint, current_app, jsonify, request

from backend.api.validation import optional_str_field, parse_json_object
from backend.core.entity_resolver import normalize_entity_key
from backend.core.temporal_engine import TemporalEngine, parse_datetime_utc, parse_query_time_range

memory_bp = Blueprint("memory_bp", __name__)

ALLOWED_UPLOAD_EXTENSIONS = {".txt", ".md", ".csv", ".log", ".json"}


@memory_bp.route("/api/memories", methods=["POST"])
def create_memory():
    services = current_app.extensions["memorymesh"]
    memory_service = services["memory_service"]
    config = services["config"]

    content = ""
    source_type = "user_input"
    source_name = "Direct Input"
    observed_at = None
    reliability_metadata = {}

    if request.content_type and "multipart/form-data" in request.content_type:
        uploaded = request.files.get("file")
        if not uploaded or not uploaded.filename:
            return jsonify({"error": "No file uploaded."}), 400

        safe_name = Path(uploaded.filename).name
        ext = Path(safe_name).suffix.lower()
        if ext not in ALLOWED_UPLOAD_EXTENSIONS:
            return jsonify({"error": f"Unsupported file extension {ext!r}. Allowed: {sorted(ALLOWED_UPLOAD_EXTENSIONS)}"}), 400

        raw_bytes = uploaded.read(config.max_upload_size_bytes + 1)
        if len(raw_bytes) > config.max_upload_size_bytes:
            return jsonify({"error": "Uploaded file exceeds maximum allowed size."}), 413

        try:
            content = raw_bytes.decode("utf-8")
        except UnicodeDecodeError:
            return jsonify({"error": "Uploaded file must be valid UTF-8 text."}), 400

        source_type = request.form.get("source_type", "document").strip() or "document"
        source_name = request.form.get("source_name", safe_name).strip() or safe_name
        observed_at = (request.form.get("observed_at") or "").strip() or None
        if observed_at is not None and parse_datetime_utc(observed_at) is None:
            return jsonify({"error": f"Field 'observed_at' must be a valid date/datetime: {observed_at!r}."}), 400
    else:
        try:
            payload = parse_json_object(request)
            content = optional_str_field(payload, "content") or ""
            source_type = optional_str_field(payload, "source_type") or "user_input"
            source_name = optional_str_field(payload, "source_name") or "Direct Input"
            observed_at = optional_str_field(payload, "observed_at")
            raw_meta = payload.get("reliability_metadata")
            if raw_meta is not None and not isinstance(raw_meta, dict):
                raise ValueError("Field 'reliability_metadata' must be a JSON object.")
            reliability_metadata = raw_meta or {}
            if observed_at is not None and parse_datetime_utc(observed_at) is None:
                raise ValueError(f"Field 'observed_at' must be a valid date/datetime: {observed_at!r}.")
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400

    if not content:
        return jsonify({"error": "Field 'content' is required and cannot be empty."}), 400

    try:
        result = memory_service.ingest_text(
            content=content,
            source_type=source_type,
            source_name=source_name,
            observed_at=observed_at,
            reliability_metadata=reliability_metadata,
        )
        return jsonify(result), 201
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400


@memory_bp.route("/api/memories", methods=["GET"])
def list_memories():
    services = current_app.extensions["memorymesh"]
    repo = services["repo"]

    entity_id = request.args.get("entity_id")
    entity_name = request.args.get("entity")
    attribute = request.args.get("attribute")
    status = request.args.get("status")
    context = request.args.get("context")
    date_filter = request.args.get("date")

    time_range = None
    if date_filter and date_filter.strip():
        time_range = parse_query_time_range(date_filter)
        if not time_range:
            return jsonify({"error": f"Invalid date filter: {date_filter!r}."}), 400

    memories = repo.list_memories(
        entity_id=entity_id,
        entity_name=entity_name,
        attribute=attribute,
        status=status,
        context=context,
    )

    if time_range:
        start, end = time_range
        memories = [m for m in memories if TemporalEngine.overlaps_range(m, start, end)]

    enriched = []
    for m in memories:
        src = repo.get_source(m.source_id)
        item = m.model_dump()
        if src:
            item["source_name"] = src.source_name
            item["source_type"] = src.source_type
            item["source_timestamp"] = src.source_timestamp
        enriched.append(item)

    return jsonify({"memories": enriched, "count": len(enriched)}), 200


@memory_bp.route("/api/memories/<memory_id>", methods=["GET"])
def get_memory_detail(memory_id: str):
    services = current_app.extensions["memorymesh"]
    provenance_service = services["provenance_service"]
    detail = provenance_service.get_memory_provenance(memory_id)
    if not detail:
        return jsonify({"error": "Memory not found."}), 404
    return jsonify(detail), 200


@memory_bp.route("/api/entities", methods=["GET"])
def list_entities():
    services = current_app.extensions["memorymesh"]
    repo = services["repo"]
    entities = [e.model_dump() for e in repo.list_entities()]
    return jsonify({"entities": entities, "count": len(entities)}), 200


@memory_bp.route("/api/entities/<entity_id>/aliases", methods=["POST"])
def add_entity_alias(entity_id: str):
    services = current_app.extensions["memorymesh"]
    repo = services["repo"]
    try:
        payload = parse_json_object(request)
        alias = optional_str_field(payload, "alias") or ""
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    if not alias:
        return jsonify({"error": "Field 'alias' is required."}), 400

    target = repo.get_entity(entity_id)
    if not target:
        return jsonify({"error": "Entity not found."}), 404

    alias_lower = alias.lower()
    alias_key = normalize_entity_key(alias)
    for other in repo.list_entities():
        if other.id == target.id:
            continue
        if other.canonical_name.lower() == alias_lower or (
            alias_key and normalize_entity_key(other.canonical_name) == alias_key
        ):
            return jsonify({"error": f"Alias {alias!r} conflicts with entity {other.canonical_name!r}."}), 409
        for existing_alias in other.aliases:
            if existing_alias.lower() == alias_lower or (
                alias_key and normalize_entity_key(existing_alias) == alias_key
            ):
                return jsonify(
                    {
                        "error": (
                            f"Alias {alias!r} conflicts with an alias already registered on entity "
                            f"{other.canonical_name!r}."
                        )
                    }
                ), 409

    updated = repo.update_entity_aliases(entity_id, [alias])
    return jsonify({"entity": updated.model_dump()}), 200
