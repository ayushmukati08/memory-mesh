"""Abstract provider interface for fact extraction, disambiguation, query parsing, and answer synthesis."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional

from backend.models.memory import ExtractedFact, ExtractionResult, MemoryRecord
from backend.models.source import SourceRecord


class BaseReasoningProvider(ABC):
    """Interface for LLM-backed or deterministic reasoning providers."""

    @abstractmethod
    def extract_facts(
        self,
        text: str,
        reference_date: Optional[str] = None,
    ) -> ExtractionResult:
        """Extract structured facts from natural language text."""

    @abstractmethod
    def analyze_ambiguous_conflict(
        self,
        new_fact: ExtractedFact,
        existing_memory: MemoryRecord,
        existing_source: Optional[SourceRecord] = None,
        new_source: Optional[SourceRecord] = None,
    ) -> Dict[str, Any]:
        """Resolve whether two ambiguous facts represent an UPDATE, CONTEXT_DIFFERENCE, or CONTRADICTION."""

    @abstractmethod
    def parse_query(
        self,
        question: str,
        reference_date: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Extract entity, attribute, temporal intent, time reference, and context from a user question."""

    @abstractmethod
    def generate_answer(
        self,
        question: str,
        memories: List[Dict[str, Any]],
        conflicts: List[Dict[str, Any]],
        query_intent: Dict[str, Any],
    ) -> str:
        """Generate an evidence-grounded natural language answer."""
