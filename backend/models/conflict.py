"""Conflict domain models."""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Optional
from pydantic import BaseModel, Field


class ConflictStatus(str, Enum):
    UNRESOLVED = "UNRESOLVED"
    RESOLVED_KEEP_A = "RESOLVED_KEEP_A"
    RESOLVED_KEEP_B = "RESOLVED_KEEP_B"
    RESOLVED_COEXIST = "RESOLVED_COEXIST"
    DISMISSED = "DISMISSED"


class ConflictRecord(BaseModel):
    id: str
    memory_a_id: str
    memory_b_id: str
    conflict_type: str
    resolution_status: ConflictStatus = ConflictStatus.UNRESOLVED
    explanation: str
    created_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


class ConflictResolutionRequest(BaseModel):
    resolution: str  # "keep_a", "keep_b", "coexist", "dismiss"
    explanation: Optional[str] = Field(default=None)
    context_a: Optional[str] = Field(default=None)
    context_b: Optional[str] = Field(default=None)
