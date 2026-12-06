"""Entity domain model."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import List
from pydantic import BaseModel, Field


class EntityRecord(BaseModel):
    id: str
    canonical_name: str
    entity_type: str = "general"
    aliases: List[str] = Field(default_factory=list)
    created_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
