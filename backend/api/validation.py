"""Shared Flask request payload validation helpers."""

from __future__ import annotations

from typing import Any, Dict, Optional, Tuple

from flask import Request

from backend.core.temporal_engine import parse_datetime_utc, parse_query_time_range


def parse_json_object(req: Request) -> Dict[str, Any]:
    """Parse an incoming JSON body and ensure it is a JSON object."""
    has_body = bool(req.data and req.data.strip())
    parsed = req.get_json(silent=True)
    if has_body and parsed is None:
        raise ValueError("Request body must be valid JSON.")
    if parsed is None:
        return {}
    if not isinstance(parsed, dict):
        raise ValueError("Request body must be a JSON object.")
    return parsed


def optional_str_field(payload: Dict[str, Any], field_name: str) -> Optional[str]:
    """Return a trimmed optional string field, rejecting non-string values."""
    value = payload.get(field_name)
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError(f"Field '{field_name}' must be a string.")
    return value.strip() or None


def parse_query_request_fields(req: Request) -> Tuple[str, Optional[str], Optional[str]]:
    """Validate and extract (question, as_of, context) from a query or chat-turn request."""
    payload = parse_json_object(req)
    question = optional_str_field(payload, "question") or ""
    as_of = optional_str_field(payload, "as_of")
    context = optional_str_field(payload, "context")

    if not question:
        raise ValueError("Field 'question' is required and cannot be empty.")
    if as_of and parse_query_time_range(as_of) is None and parse_datetime_utc(as_of) is None:
        raise ValueError(f"Invalid 'as_of' date/time value: {as_of!r}.")
    return question, as_of, context
