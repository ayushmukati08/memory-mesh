"""Provenance and audit trail inspection service."""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional

from backend.storage.memory_repository import MemoryRepository

_CORROBORATING_SOURCE_RE = re.compile(r"\[source_id:([^\]]+)\]")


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

        corroborating_sources: List[Dict[str, Any]] = []
        seen_source_ids = {memory.source_id}
        for op in operations:
            for sid in _CORROBORATING_SOURCE_RE.findall(op.explanation or ""):
                sid_clean = sid.strip()
                if not sid_clean or sid_clean in seen_source_ids:
                    continue
                seen_source_ids.add(sid_clean)
                c_src = self.repo.get_source(sid_clean)
                if c_src is not None:
                    corroborating_sources.append(c_src.model_dump())

        conflicts = [
            c.model_dump()
            for c in self.repo.list_conflicts()
            if c.memory_a_id == memory_id or c.memory_b_id == memory_id
        ]
        return {
            "memory": memory.model_dump(),
            "entity": entity.model_dump() if entity else None,
            "source": source.model_dump() if source else None,
            "corroborating_sources": corroborating_sources,
            "relations": [r.model_dump() for r in relations],
            "operations": [o.model_dump() for o in operations],
            "conflicts": conflicts,
        }
