"""Source provenance domain model."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict
from pydantic import BaseModel, Field


SOURCE_RELIABILITY_PRIORS: Dict[str, float] = {
    "official_report": 0.95,
    "deployment_report": 0.92,
    "document": 0.85,
    "imported_dataset": 0.85,
    "user_input": 0.80,
    "conversation": 0.78,
    "external_reference": 0.72,
    "unverified": 0.50,
}


class SourceRecord(BaseModel):
    id: str
    source_type: str = "user_input"
    source_name: str = "Direct Input"
    original_content: str
    source_timestamp: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    reliability_metadata: Dict[str, Any] = Field(default_factory=dict)

    @property
    def reliability_score(self) -> float:
        explicit = self.reliability_metadata.get("reliability_score")
        if isinstance(explicit, (int, float)):
            return max(0.0, min(1.0, float(explicit)))
        return SOURCE_RELIABILITY_PRIORS.get(self.source_type, 0.75)
