"""Context-aware and temporal memory query service."""

from __future__ import annotations

from contextlib import nullcontext
import time
from typing import Any, Dict, List, Optional

from backend.core.answer_generator import AnswerGenerator
from backend.core.memory_retriever import MemoryRetriever
from backend.models.conflict import ConflictStatus
from backend.providers.base import BaseReasoningProvider
from backend.providers.gemini_provider import is_current_time_reference
from backend.storage.memory_repository import MemoryRepository


class RetrievalService:
    """Handles question parsing, structured+semantic+temporal retrieval, and answer synthesis."""

    def __init__(
        self,
        repo: MemoryRepository,
        provider: BaseReasoningProvider,
        retriever: MemoryRetriever,
        answer_generator: AnswerGenerator,
        max_retrieved_memories: int = 10,
    ) -> None:
        self.repo = repo
        self.provider = provider
        self.retriever = retriever
        self.answer_generator = answer_generator
        self.max_retrieved_memories = max_retrieved_memories

    def answer_question(
        self,
        question: str,
        as_of: Optional[str] = None,
        context: Optional[str] = None,
        reference_date: Optional[str] = None,
    ) -> Dict[str, Any]:
        if not question or not question.strip():
            raise ValueError("Question must not be empty.")

        start_time = time.perf_counter()
        budget_ctx = (
            self.provider.query_budget()
            if hasattr(self.provider, "query_budget")
            else nullcontext()
        )
        with budget_ctx:
            intent = self.provider.parse_query(question.strip(), reference_date=reference_date)

            effective_as_of = as_of or intent.get("time_reference")
            if is_current_time_reference(effective_as_of):
                effective_as_of = None
            if is_current_time_reference(intent.get("time_reference")):
                intent["time_reference"] = None
            effective_context = context or intent.get("context")
            if effective_as_of and intent.get("intent") == "current":
                intent["intent"] = "historical"

            candidates = self.retriever.retrieve_for_query(
                question=question.strip(),
                entity_mention=intent.get("entity"),
                attribute=intent.get("attribute"),
                context=effective_context,
                as_of=effective_as_of,
                intent=intent.get("intent", "current"),
                top_k=self.max_retrieved_memories,
            )

            enriched_memories: List[Dict[str, Any]] = []
            memory_ids_used = set()
            for cand in candidates:
                m = cand.memory
                memory_ids_used.add(m.id)
                src = self.repo.get_source(m.source_id)
                item = m.model_dump()
                item["retrieval_score"] = round(cand.score, 3)
                item["match_signals"] = cand.match_signals
                if src:
                    item["source_name"] = src.source_name
                    item["source_type"] = src.source_type
                    item["source_timestamp"] = src.source_timestamp
                    item["original_content"] = src.original_content
                enriched_memories.append(item)

            # Find unresolved conflicts touching any retrieved memory
            all_unresolved = self.repo.list_conflicts(status=ConflictStatus.UNRESOLVED.value)
            relevant_conflicts = [
                c.model_dump()
                for c in all_unresolved
                if c.memory_a_id in memory_ids_used or c.memory_b_id in memory_ids_used
            ]

            response = self.answer_generator.generate(
                question=question.strip(),
                memories=enriched_memories,
                conflicts=relevant_conflicts,
                query_intent=intent,
            )

        elapsed_ms = (time.perf_counter() - start_time) * 1000.0
        self.repo.log_retrieval(
            query_text=question.strip(),
            as_of=effective_as_of,
            context=effective_context,
            retrieved_count=len(enriched_memories),
            latency_ms=elapsed_ms,
        )
        return response
