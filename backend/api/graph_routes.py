"""Memory graph routes backed by NetworkX."""

from __future__ import annotations

from flask import Blueprint, current_app, jsonify

graph_bp = Blueprint("graph_bp", __name__)


@graph_bp.route("/api/entities/<entity_id>/graph", methods=["GET"])
def get_entity_graph(entity_id: str):
    services = current_app.extensions["memorymesh"]
    repo = services["repo"]
    graph_store = services["graph_store"]

    entity = repo.get_entity(entity_id)
    if not entity:
        return jsonify({"error": "Entity not found."}), 404

    graph_data = graph_store.get_entity_subgraph(entity_id)
    return jsonify({"entity": entity.model_dump(), **graph_data}), 200


@graph_bp.route("/api/graph", methods=["GET"])
def get_full_graph():
    services = current_app.extensions["memorymesh"]
    graph_store = services["graph_store"]
    return jsonify(graph_store.get_full_graph()), 200
