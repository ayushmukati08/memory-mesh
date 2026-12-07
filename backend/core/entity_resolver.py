"""Entity identification and careful alias resolution (no blind fuzzy merging)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import List, Optional, Tuple

from backend.models.entity import EntityRecord
from backend.storage.memory_repository import MemoryRepository


def normalize_entity_key(name: str) -> str:
    """Normalize possessives/punctuation/whitespace/hyphens while preserving distinguishing tokens/numbers/letters."""
    cleaned = name.strip().lower().replace("\u2019", "'").replace("\u2018", "'")
    cleaned = re.sub(r"'s(?=\s|$)", "", cleaned)
    cleaned = re.sub(r"s'(?=\s|$)", "s", cleaned)
    cleaned = re.sub(r"'(?=\s|$)", "", cleaned)
    cleaned = re.sub(r"[\s_\-]+", " ", cleaned)
    cleaned = re.sub(r"[^a-z0-9\s]", "", cleaned)
    return re.sub(r"\s+", " ", cleaned).strip()


@dataclass
class EntityResolutionResult:
    entity: EntityRecord
    created: bool
    match_confidence: float
    match_reason: str
    ambiguous_candidates: List[str]


class EntityResolver:
    """Resolves entity mentions against stored entities without unsafe fuzzy merging."""

    def __init__(self, repo: MemoryRepository) -> None:
        self.repo = repo

    def resolve_or_create(
        self,
        mention: str,
        entity_type: str = "general",
        explicit_aliases: Optional[List[str]] = None,
    ) -> EntityResolutionResult:
        mention_clean = mention.strip()
        mention_key = normalize_entity_key(mention_clean)
        entities = self.repo.list_entities()

        # 1. Exact canonical match (case-insensitive)
        for ent in entities:
            if ent.canonical_name.lower() == mention_clean.lower():
                return EntityResolutionResult(
                    entity=ent,
                    created=False,
                    match_confidence=1.0,
                    match_reason="exact_canonical_match",
                    ambiguous_candidates=[],
                )

        # 2. Exact alias match
        for ent in entities:
            for alias in ent.aliases:
                if alias.lower() == mention_clean.lower():
                    return EntityResolutionResult(
                        entity=ent,
                        created=False,
                        match_confidence=0.97,
                        match_reason=f"exact_alias_match:{alias}",
                        ambiguous_candidates=[],
                    )

        # 3. Structural normalization match (e.g. "Server-A" <-> "Server A")
        for ent in entities:
            if normalize_entity_key(ent.canonical_name) == mention_key:
                self.repo.update_entity_aliases(ent.id, [mention_clean])
                return EntityResolutionResult(
                    entity=ent,
                    created=False,
                    match_confidence=0.95,
                    match_reason="normalized_name_match",
                    ambiguous_candidates=[],
                )
            for alias in ent.aliases:
                if normalize_entity_key(alias) == mention_key:
                    return EntityResolutionResult(
                        entity=ent,
                        created=False,
                        match_confidence=0.93,
                        match_reason="normalized_alias_match",
                        ambiguous_candidates=[],
                    )

        # 4. Detect potential ambiguous candidates WITHOUT silently merging them (Rule 7)
        ambiguous: List[str] = []
        mention_tokens = set(mention_key.split())
        for ent in entities:
            ent_tokens = set(normalize_entity_key(ent.canonical_name).split())
            if not mention_tokens or not ent_tokens:
                continue
            overlap = len(mention_tokens & ent_tokens) / max(len(mention_tokens | ent_tokens), 1)
            # Example: "Production machine A" vs "Server A" -> shares "a", do NOT merge!
            if 0.3 <= overlap < 1.0:
                ambiguous.append(ent.canonical_name)

        created_entity = self.repo.create_entity(
            canonical_name=mention_clean,
            entity_type=entity_type,
            aliases=explicit_aliases or [],
        )
        return EntityResolutionResult(
            entity=created_entity,
            created=True,
            match_confidence=0.80 if ambiguous else 1.0,
            match_reason="created_new_with_ambiguous_candidates" if ambiguous else "created_new_entity",
            ambiguous_candidates=ambiguous,
        )

    def find_matching_entities(self, mention: str) -> List[Tuple[EntityRecord, float]]:
        """Lookup entities matching a query mention without creating new records."""
        mention_clean = mention.strip()
        mention_key = normalize_entity_key(mention_clean)
        results: List[Tuple[EntityRecord, float]] = []

        for ent in self.repo.list_entities():
            if ent.canonical_name.lower() == mention_clean.lower():
                results.append((ent, 1.0))
                continue
            if any(a.lower() == mention_clean.lower() for a in ent.aliases):
                results.append((ent, 0.97))
                continue
            if normalize_entity_key(ent.canonical_name) == mention_key:
                results.append((ent, 0.95))
                continue
            if any(normalize_entity_key(a) == mention_key for a in ent.aliases):
                results.append((ent, 0.93))
                continue
            # Partial token containment for queries like "production server" -> "Server A"
            ent_key = normalize_entity_key(ent.canonical_name)
            if mention_key and (mention_key in ent_key or ent_key in mention_key):
                results.append((ent, 0.78))

        results.sort(key=lambda x: x[1], reverse=True)
        return results
