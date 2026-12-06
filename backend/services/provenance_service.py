"""Provenance and audit trail inspection service."""

from __future__ import annotations

from typing import Any, Dict, Optional

from backend.storage.memory_repository import MemoryRepository


class ProvenanceService:
    """Provides full provenance, operation history, and conflict links for any memory."""

    def __init__(self, repo: MemoryRepository) -> None:
        self.repo = repo

    def get_memory_provenance(self, memory_id: str) -> Optional[Dict[str, Any]]:
        memory = self.repo.get_memory(memory_id)
        if not memory:
            return None
        source = self.repo.get_source(memory.source_id)
        entity = self.repo.get_entity(memory.entity_id)
        relations = self.repo.list_relations(memory_id=memory_id)
        operations = self.repo.list_operations(memory_id=memory_id)
        conflicts = [
            c.model_dump()
            for c in self.repo.list_conflicts()
            if c.memory_a_id == memory_id or c.memory_b_id == memory_id
        ]
        return {
            "memory": memory.model_dump(),
            "entity": entity.model_dump() if entity else None,
            "source": source.model_dump() if source else None,
            "relations": [r.model_dump() for r in relations],
            "operations": [o.model_dump() for o in operations],
            "conflicts": conflicts,
        }
