"""Memory, extraction, relation, and operation domain models."""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
import re
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field, field_validator, model_validator


class MemoryStatus(str, Enum):
    ACTIVE = "ACTIVE"
    HISTORICAL = "HISTORICAL"
    UNCERTAIN = "UNCERTAIN"
    DISPUTED = "DISPUTED"


class ResolutionAction(str, Enum):
    ADD = "ADD"
    UPDATE = "UPDATE"
    COEXIST = "COEXIST"
    FLAG = "FLAG"


class RelationType(str, Enum):
    SUPERSEDES = "SUPERSEDES"
    CONFLICTS_WITH = "CONFLICTS_WITH"
    SUPPORTS = "SUPPORTS"
    RELATED_TO = "RELATED_TO"
    DEPENDS_ON = "DEPENDS_ON"


class ConflictRelation(str, Enum):
    SAME_FACT = "SAME_FACT"
    UPDATE = "UPDATE"
    CONTRADICTION = "CONTRADICTION"
    CONTEXT_DIFFERENCE = "CONTEXT_DIFFERENCE"
    UNRELATED = "UNRELATED"
    UNCERTAIN = "UNCERTAIN"


class ExtractedFact(BaseModel):
    entity: str = Field(min_length=1, description="Subject entity name.")
    entity_type: str = Field(default="general", description="Category such as server, person, organization, project, service, preference.")
    attribute: str = Field(min_length=1, description="Normalized attribute name in snake_case.")
    value: str = Field(min_length=1, description="Extracted value for the attribute.")
    relationship: Optional[str] = Field(default=None, description="Optional relationship label if relational.")
    context: str = Field(default="general", description="Contextual scope such as production, development, consultant, full_time, etc.")
    valid_from: Optional[str] = Field(default=None, description="ISO date/datetime when the fact became true, or null if unknown.")
    valid_to: Optional[str] = Field(default=None, description="ISO date/datetime when the fact stopped being true, or null if open/unknown.")
    is_historical: bool = Field(default=False, description="True if statement explicitly describes past/former state.")
    is_explicit_update: bool = Field(default=False, description="True if statement explicitly indicates transition, migration, change, or replacement.")
    is_negation: bool = Field(default=False, description="True if statement explicitly negates or stops a state.")
    is_uncertain: bool = Field(default=False, description="True if hedged or speculative (e.g. maybe, might, allegedly, rumored).")
    previous_value: Optional[str] = Field(default=None, description="Explicit prior value mentioned in an update like 'migrated from X to Y'.")
    extraction_confidence: float = Field(default=0.85, ge=0.0, le=1.0)
    raw_clause: Optional[str] = Field(default=None, description="Source sentence or clause.")

    @field_validator("entity", "attribute", "value", "context", mode="before")
    @classmethod
    def strip_text(cls, v: Any) -> Any:
        if isinstance(v, str):
            return v.strip()
        return v

    @field_validator("entity", "value")
    @classmethod
    def require_meaningful_text(cls, v: str) -> str:
        if not re.search(r"[A-Za-z0-9]", v):
            raise ValueError("Field must contain alphanumeric content.")
        return v

    @field_validator("context", mode="before")
    @classmethod
    def normalize_context(cls, v: Any) -> str:
        if not v or not isinstance(v, str):
            return "general"
        cleaned = re.sub(r"[^a-z0-9]+", "_", v.strip().lower()).strip("_")
        return cleaned or "general"

    @model_validator(mode="after")
    def validate_temporal_order(self) -> "ExtractedFact":
        if self.valid_from and self.valid_to:
            from backend.core.temporal_engine import TemporalEngine

            cmp_res = TemporalEngine.compare_dates(self.valid_from, self.valid_to)
            if cmp_res is not None and cmp_res > 0:
                raise ValueError("valid_from cannot be strictly later than valid_to.")
        return self


class ExtractionResult(BaseModel):
    facts: List[ExtractedFact] = Field(default_factory=list)
    extraction_method: str = "rule_based"


class MemoryRecord(BaseModel):
    id: str
    entity_id: str
    entity_name: Optional[str] = None
    attribute: str
    value: str
    context: str = "general"
    valid_from: Optional[str] = None
    valid_to: Optional[str] = None
    observed_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    recorded_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    confidence_score: float = Field(default=0.75, ge=0.0, le=1.0)
    status: MemoryStatus = MemoryStatus.ACTIVE
    source_id: str
    confidence_breakdown: Optional[Dict[str, float]] = None


class MemoryRelationRecord(BaseModel):
    id: str
    source_memory_id: str
    target_memory_id: str
    relation_type: RelationType
    created_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


class MemoryOperationRecord(BaseModel):
    id: str
    new_memory_id: str
    action: ResolutionAction
    affected_memory_ids: List[str] = Field(default_factory=list)
    explanation: str
    confidence_score: float = Field(default=0.75, ge=0.0, le=1.0)
    created_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


class ResolutionDecision(BaseModel):
    action: ResolutionAction
    reason: str
    affected_memory_ids: List[str] = Field(default_factory=list)
    confidence: float = Field(ge=0.0, le=1.0)
    relation_detected: ConflictRelation = ConflictRelation.UNRELATED
    close_previous_valid_to: Optional[str] = None
    mark_new_as_status: MemoryStatus = MemoryStatus.ACTIVE
    details: Dict[str, Any] = Field(default_factory=dict)
