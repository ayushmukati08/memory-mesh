"""Persistent chat conversation and message API routes."""

from __future__ import annotations

import logging

from flask import Blueprint, current_app, jsonify, request

from backend.api.validation import optional_str_field, parse_json_object, parse_query_request_fields
from backend.providers.gemini_provider import _sanitize_error_message

logger = logging.getLogger(__name__)
chat_bp = Blueprint("chat_bp", __name__)


@chat_bp.route("/api/conversations", methods=["GET"])
def list_conversations():
    services = current_app.extensions["memorymesh"]
    repo = services["repo"]
    conversations = [c.model_dump() for c in repo.list_conversations()]
    return jsonify({"conversations": conversations, "count": len(conversations)}), 200


@chat_bp.route("/api/conversations", methods=["POST"])
def create_conversation():
    services = current_app.extensions["memorymesh"]
    repo = services["repo"]

    try:
        payload = parse_json_object(request)
        title = optional_str_field(payload, "title")
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    conversation = repo.create_conversation(title=title)
    return jsonify({"conversation": conversation.model_dump()}), 201


@chat_bp.route("/api/conversations/<conversation_id>", methods=["GET"])
def get_conversation(conversation_id: str):
    services = current_app.extensions["memorymesh"]
    repo = services["repo"]

    conversation = repo.get_conversation(conversation_id)
    if not conversation:
        return jsonify({"error": "Conversation not found."}), 404

    messages = [m.model_dump() for m in repo.list_chat_messages(conversation_id)]
    return jsonify(
        {
            "conversation": conversation.model_dump(),
            "messages": messages,
        }
    ), 200


@chat_bp.route("/api/conversations/<conversation_id>", methods=["PATCH"])
def rename_conversation(conversation_id: str):
    services = current_app.extensions["memorymesh"]
    repo = services["repo"]

    try:
        payload = parse_json_object(request)
        title = optional_str_field(payload, "title")
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    if not title:
        return jsonify({"error": "Field 'title' is required and cannot be empty."}), 400

    updated = repo.rename_conversation(conversation_id, title)
    if not updated:
        return jsonify({"error": "Conversation not found."}), 404
    return jsonify({"conversation": updated.model_dump()}), 200


@chat_bp.route("/api/conversations/<conversation_id>", methods=["DELETE"])
def delete_conversation(conversation_id: str):
    services = current_app.extensions["memorymesh"]
    repo = services["repo"]

    deleted = repo.delete_conversation(conversation_id)
    if not deleted:
        return jsonify({"error": "Conversation not found."}), 404
    return jsonify({"deleted": True, "conversation_id": conversation_id}), 200


@chat_bp.route("/api/conversations/<conversation_id>/messages", methods=["POST"])
def send_conversation_message(conversation_id: str):
    services = current_app.extensions["memorymesh"]
    repo = services["repo"]
    retrieval_service = services["retrieval_service"]

    if not repo.get_conversation(conversation_id):
        return jsonify({"error": "Conversation not found."}), 404

    try:
        question, as_of, context = parse_query_request_fields(request)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    prior_messages = [m.model_dump() for m in repo.list_chat_messages(conversation_id)]
    try:
        result = retrieval_service.answer_question(
            question=question,
            as_of=as_of,
            context=context,
            conversation_history=prior_messages,
        )
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    except Exception as exc:
        logger.exception("Unexpected error handling /api/conversations/%s/messages", conversation_id)
        config = services.get("config")
        secret = config.gemini_api_key if config is not None else ""
        return jsonify({"error": f"Query processing failed: {_sanitize_error_message(exc, secret)}"}), 500

    saved_msg = repo.add_chat_message(
        conversation_id=conversation_id,
        question=question,
        as_of=as_of,
        context=context,
        response=result,
    )
    if not saved_msg:
        return jsonify({"error": "Conversation not found."}), 404

    updated_conv = repo.get_conversation(conversation_id)
    return jsonify(
        {
            "conversation": updated_conv.model_dump() if updated_conv else None,
            "message": saved_msg.model_dump(),
        }
    ), 201
