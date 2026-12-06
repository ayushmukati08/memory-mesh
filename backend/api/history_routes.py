"""Entity history, timeline, and memory operation audit routes."""

from __future__ import annotations

from collections import defaultdict
from flask import Blueprint, current_app, jsonify, request

history_bp = Blueprint("history_bp", __name__)


@history_bp.route("/api/entities/<entity_id>/history", methods=["GET"])
def get_entity_history(entity_id: str):
    services = current_app.extensions["memorymesh"]
    repo = services["repo"]

    entity = repo.get_entity(entity_id)
    if not entity:
        return jsonify({"error": "Entity not found."}), 404

    memories = repo.find_candidate_memories(entity_id=entity_id)
    ordered = sorted(
        memories,
        key=lambda m: (m.valid_from or m.observed_at or "", m.recorded_at),
    )

    timeline_by_attribute = defaultdict(list)
    history_items = []
    for mem in ordered:
        src = repo.get_source(mem.source_id)
        item = mem.model_dump()
        if src:
            item["source_name"] = src.source_name
            item["source_type"] = src.source_type
            item["source_timestamp"] = src.source_timestamp
        history_items.append(item)
        timeline_by_attribute[mem.attribute].append(item)

    return jsonify(
        {
            "entity": entity.model_dump(),
            "history": history_items,
            "timeline_by_attribute": dict(timeline_by_attribute),
        }
    ), 200


@history_bp.route("/api/operations", methods=["GET"])
def list_operations():
    services = current_app.extensions["memorymesh"]
    repo = services["repo"]
    memory_id = request.args.get("memory_id")
    ops = [o.model_dump() for o in repo.list_operations(memory_id=memory_id)]
    return jsonify({"operations": ops, "count": len(ops)}), 200
