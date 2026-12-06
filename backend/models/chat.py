"""Persistent chat conversation and message domain models."""

from __future__ import annotations

from typing import Any, Dict, Optional
from pydantic import BaseModel, Field


class ChatConversationRecord(BaseModel):
    id: str
    title: str = "New Conversation"
    created_at: str
    updated_at: str
    message_count: int = 0
    last_message_preview: Optional[str] = None


class ChatMessageRecord(BaseModel):
    id: str
    conversation_id: str
    question: str
    as_of: Optional[str] = None
    context: Optional[str] = None
    answer: str
    answerable: bool = False
    confidence: float = 0.0
    response: Dict[str, Any] = Field(default_factory=dict)
    created_at: str
