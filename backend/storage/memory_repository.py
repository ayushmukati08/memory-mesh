"""SQLite repository for entities, sources, memories, relations, operations, and conflicts."""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from backend.models.chat import ChatConversationRecord, ChatMessageRecord
from backend.models.conflict import ConflictRecord, ConflictStatus
from backend.models.entity import EntityRecord
from backend.models.memory import (
    MemoryOperationRecord,
    MemoryRecord,
    MemoryRelationRecord,
    MemoryStatus,
    RelationType,
    ResolutionAction,
)
from backend.models.source import SourceRecord
from backend.storage.database import Database


def _derive_conversation_title(question: str, max_len: int = 60) -> str:
    """Create a concise conversation title from the opening user question."""
    cleaned = " ".join((question or "").split()).strip().rstrip("?.!")
    if not cleaned:
        return "New Conversation"
    if len(cleaned) <= max_len:
        return cleaned
    truncated = cleaned[:max_len].rsplit(" ", 1)[0].strip()
    return f"{truncated or cleaned[:max_len].strip()}..."


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class MemoryRepository:
    """Authoritative structured persistence layer backed by SQLite."""

    def __init__(self, db: Database) -> None:
        self.db = db

    # ------------------------------------------------------------------
    # Entities
    # ------------------------------------------------------------------
    def create_entity(
        self,
        canonical_name: str,
        entity_type: str = "general",
        aliases: Optional[List[str]] = None,
        entity_id: Optional[str] = None,
    ) -> EntityRecord:
        record = EntityRecord(
            id=entity_id or str(uuid.uuid4()),
            canonical_name=canonical_name.strip(),
            entity_type=entity_type.strip() or "general",
            aliases=sorted(set(a.strip() for a in (aliases or []) if a.strip())),
            created_at=_now_iso(),
        )
        with self.db.connection() as conn:
            conn.execute(
                """
                INSERT INTO entities (id, canonical_name, entity_type, aliases, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    record.id,
                    record.canonical_name,
                    record.entity_type,
                    json.dumps(record.aliases),
                    record.created_at,
                ),
            )
        return record

    def get_entity(self, entity_id: str) -> Optional[EntityRecord]:
        with self.db.connection() as conn:
            row = conn.execute("SELECT * FROM entities WHERE id = ?", (entity_id,)).fetchone()
        return self._row_to_entity(row) if row else None

    def list_entities(self) -> List[EntityRecord]:
        with self.db.connection() as conn:
            rows = conn.execute("SELECT * FROM entities ORDER BY canonical_name ASC").fetchall()
        return [self._row_to_entity(r) for r in rows]

    def update_entity_aliases(self, entity_id: str, new_aliases: List[str]) -> Optional[EntityRecord]:
        existing = self.get_entity(entity_id)
        if not existing:
            return None
        merged = sorted(set(existing.aliases + [a.strip() for a in new_aliases if a.strip()]))
        with self.db.connection() as conn:
            conn.execute(
                "UPDATE entities SET aliases = ? WHERE id = ?",
                (json.dumps(merged), entity_id),
            )
        existing.aliases = merged
        return existing

    @staticmethod
    def _row_to_entity(row: Any) -> EntityRecord:
        return EntityRecord(
            id=row["id"],
            canonical_name=row["canonical_name"],
            entity_type=row["entity_type"],
            aliases=json.loads(row["aliases"] or "[]"),
            created_at=row["created_at"],
        )

    # ------------------------------------------------------------------
    # Sources
    # ------------------------------------------------------------------
    def create_source(
        self,
        source_type: str,
        source_name: str,
        original_content: str,
        source_timestamp: Optional[str] = None,
        reliability_metadata: Optional[Dict[str, Any]] = None,
        source_id: Optional[str] = None,
    ) -> SourceRecord:
        record = SourceRecord(
            id=source_id or str(uuid.uuid4()),
            source_type=source_type or "user_input",
            source_name=source_name or "Direct Input",
            original_content=original_content,
            source_timestamp=source_timestamp or _now_iso(),
            reliability_metadata=reliability_metadata or {},
        )
        with self.db.connection() as conn:
            conn.execute(
                """
                INSERT INTO sources (id, source_type, source_name, original_content, source_timestamp, reliability_metadata)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    record.id,
                    record.source_type,
                    record.source_name,
                    record.original_content,
                    record.source_timestamp,
                    json.dumps(record.reliability_metadata),
                ),
            )
        return record

    def get_source(self, source_id: str) -> Optional[SourceRecord]:
        with self.db.connection() as conn:
            row = conn.execute("SELECT * FROM sources WHERE id = ?", (source_id,)).fetchone()
        return self._row_to_source(row) if row else None

    def list_sources(self) -> List[SourceRecord]:
        with self.db.connection() as conn:
            rows = conn.execute("SELECT * FROM sources ORDER BY source_timestamp DESC").fetchall()
        return [self._row_to_source(r) for r in rows]

    @staticmethod
    def _row_to_source(row: Any) -> SourceRecord:
        return SourceRecord(
            id=row["id"],
            source_type=row["source_type"],
            source_name=row["source_name"],
            original_content=row["original_content"],
            source_timestamp=row["source_timestamp"],
            reliability_metadata=json.loads(row["reliability_metadata"] or "{}"),
        )

    # ------------------------------------------------------------------
    # Memories
    # ------------------------------------------------------------------
    def create_memory(
        self,
        entity_id: str,
        attribute: str,
        value: str,
        source_id: str,
        context: str = "general",
        valid_from: Optional[str] = None,
        valid_to: Optional[str] = None,
        observed_at: Optional[str] = None,
        confidence_score: float = 0.75,
        status: MemoryStatus = MemoryStatus.ACTIVE,
        confidence_breakdown: Optional[Dict[str, float]] = None,
        memory_id: Optional[str] = None,
    ) -> MemoryRecord:
        now = _now_iso()
        record = MemoryRecord(
            id=memory_id or str(uuid.uuid4()),
            entity_id=entity_id,
            attribute=attribute,
            value=value,
            context=context or "general",
            valid_from=valid_from,
            valid_to=valid_to,
            observed_at=observed_at or now,
            recorded_at=now,
            confidence_score=confidence_score,
            status=status,
            source_id=source_id,
            confidence_breakdown=confidence_breakdown or {},
        )
        with self.db.connection() as conn:
            conn.execute(
                """
                INSERT INTO memories (
                    id, entity_id, attribute, value, context, valid_from, valid_to,
                    observed_at, recorded_at, confidence_score, status, source_id, confidence_breakdown
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    record.id,
                    record.entity_id,
                    record.attribute,
                    record.value,
                    record.context,
                    record.valid_from,
                    record.valid_to,
                    record.observed_at,
                    record.recorded_at,
                    record.confidence_score,
                    record.status.value,
                    record.source_id,
                    json.dumps(record.confidence_breakdown or {}),
                ),
            )
        entity = self.get_entity(entity_id)
        if entity:
            record.entity_name = entity.canonical_name
        return record

    def get_memory(self, memory_id: str) -> Optional[MemoryRecord]:
        with self.db.connection() as conn:
            row = conn.execute(
                """
                SELECT m.*, e.canonical_name AS entity_name
                FROM memories m
                JOIN entities e ON m.entity_id = e.id
                WHERE m.id = ?
                """,
                (memory_id,),
            ).fetchone()
        return self._row_to_memory(row) if row else None

    def list_memories(
        self,
        entity_id: Optional[str] = None,
        entity_name: Optional[str] = None,
        attribute: Optional[str] = None,
        status: Optional[str] = None,
        context: Optional[str] = None,
        limit: int = 500,
    ) -> List[MemoryRecord]:
        clauses: List[str] = []
        params: List[Any] = []
        if entity_id:
            clauses.append("m.entity_id = ?")
            params.append(entity_id)
        if entity_name:
            clauses.append("(LOWER(e.canonical_name) = LOWER(?) OR LOWER(e.aliases) LIKE LOWER(?))")
            params.extend([entity_name.strip(), f'%"{entity_name.strip()}"%'])
        if attribute:
            clauses.append("LOWER(m.attribute) = LOWER(?)")
            params.append(attribute.strip())
        if status:
            clauses.append("UPPER(m.status) = UPPER(?)")
            params.append(status.strip())
        if context:
            clauses.append("LOWER(m.context) = LOWER(?)")
            params.append(context.strip())

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        sql = f"""
            SELECT m.*, e.canonical_name AS entity_name
            FROM memories m
            JOIN entities e ON m.entity_id = e.id
            {where_sql}
            ORDER BY COALESCE(m.valid_from, m.observed_at) DESC, m.recorded_at DESC
            LIMIT ?
        """
        params.append(limit)
        with self.db.connection() as conn:
            rows = conn.execute(sql, tuple(params)).fetchall()
        return [self._row_to_memory(r) for r in rows]

    def find_candidate_memories(
        self,
        entity_id: str,
        attribute: Optional[str] = None,
    ) -> List[MemoryRecord]:
        with self.db.connection() as conn:
            if attribute:
                rows = conn.execute(
                    """
                    SELECT m.*, e.canonical_name AS entity_name
                    FROM memories m
                    JOIN entities e ON m.entity_id = e.id
                    WHERE m.entity_id = ? AND LOWER(m.attribute) = LOWER(?)
                    ORDER BY m.recorded_at DESC
                    """,
                    (entity_id, attribute),
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT m.*, e.canonical_name AS entity_name
                    FROM memories m
                    JOIN entities e ON m.entity_id = e.id
                    WHERE m.entity_id = ?
                    ORDER BY m.recorded_at DESC
                    """,
                    (entity_id,),
                ).fetchall()
        return [self._row_to_memory(r) for r in rows]

    def transition_memory_state(
        self,
        memory_id: str,
        status: Optional[MemoryStatus] = None,
        valid_to: Optional[str] = None,
        confidence_score: Optional[float] = None,
        context: Optional[str] = None,
    ) -> Optional[MemoryRecord]:
        """Update temporal/status metadata without deleting or overwriting value/source."""
        updates: List[str] = []
        params: List[Any] = []
        if status is not None:
            updates.append("status = ?")
            params.append(status.value)
        if valid_to is not None:
            updates.append("valid_to = ?")
            params.append(valid_to)
        if confidence_score is not None:
            updates.append("confidence_score = ?")
            params.append(max(0.0, min(1.0, float(confidence_score))))
        if context is not None:
            updates.append("context = ?")
            params.append(context)
        if not updates:
            return self.get_memory(memory_id)

        params.append(memory_id)
        with self.db.connection() as conn:
            conn.execute(
                f"UPDATE memories SET {', '.join(updates)} WHERE id = ?",
                tuple(params),
            )
        return self.get_memory(memory_id)

    @staticmethod
    def _row_to_memory(row: Any) -> MemoryRecord:
        return MemoryRecord(
            id=row["id"],
            entity_id=row["entity_id"],
            entity_name=row["entity_name"] if "entity_name" in row.keys() else None,
            attribute=row["attribute"],
            value=row["value"],
            context=row["context"],
            valid_from=row["valid_from"],
            valid_to=row["valid_to"],
            observed_at=row["observed_at"],
            recorded_at=row["recorded_at"],
            confidence_score=float(row["confidence_score"]),
            status=MemoryStatus(row["status"]),
            source_id=row["source_id"],
            confidence_breakdown=json.loads(row["confidence_breakdown"] or "{}"),
        )

    # ------------------------------------------------------------------
    # Relations
    # ------------------------------------------------------------------
    def create_relation(
        self,
        source_memory_id: str,
        target_memory_id: str,
        relation_type: RelationType,
    ) -> MemoryRelationRecord:
        record = MemoryRelationRecord(
            id=str(uuid.uuid4()),
            source_memory_id=source_memory_id,
            target_memory_id=target_memory_id,
            relation_type=relation_type,
            created_at=_now_iso(),
        )
        with self.db.connection() as conn:
            conn.execute(
                """
                INSERT INTO memory_relations (id, source_memory_id, target_memory_id, relation_type, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    record.id,
                    record.source_memory_id,
                    record.target_memory_id,
                    record.relation_type.value,
                    record.created_at,
                ),
            )
        return record

    def list_relations(self, memory_id: Optional[str] = None) -> List[MemoryRelationRecord]:
        with self.db.connection() as conn:
            if memory_id:
                rows = conn.execute(
                    """
                    SELECT * FROM memory_relations
                    WHERE source_memory_id = ? OR target_memory_id = ?
                    ORDER BY created_at ASC
                    """,
                    (memory_id, memory_id),
                ).fetchall()
            else:
                rows = conn.execute("SELECT * FROM memory_relations ORDER BY created_at ASC").fetchall()
        return [
            MemoryRelationRecord(
                id=r["id"],
                source_memory_id=r["source_memory_id"],
                target_memory_id=r["target_memory_id"],
                relation_type=RelationType(r["relation_type"]),
                created_at=r["created_at"],
            )
            for r in rows
        ]

    # ------------------------------------------------------------------
    # Operations History
    # ------------------------------------------------------------------
    def create_operation(
        self,
        new_memory_id: str,
        action: ResolutionAction,
        affected_memory_ids: List[str],
        explanation: str,
        confidence_score: float,
    ) -> MemoryOperationRecord:
        record = MemoryOperationRecord(
            id=str(uuid.uuid4()),
            new_memory_id=new_memory_id,
            action=action,
            affected_memory_ids=affected_memory_ids,
            explanation=explanation,
            confidence_score=confidence_score,
            created_at=_now_iso(),
        )
        with self.db.connection() as conn:
            conn.execute(
                """
                INSERT INTO memory_operations (id, new_memory_id, action, affected_memory_ids, explanation, confidence_score, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    record.id,
                    record.new_memory_id,
                    record.action.value,
                    json.dumps(record.affected_memory_ids),
                    record.explanation,
                    record.confidence_score,
                    record.created_at,
                ),
            )
        return record

    def list_operations(self, memory_id: Optional[str] = None) -> List[MemoryOperationRecord]:
        with self.db.connection() as conn:
            if memory_id:
                rows = conn.execute(
                    """
                    SELECT * FROM memory_operations
                    WHERE new_memory_id = ? OR affected_memory_ids LIKE ?
                    ORDER BY created_at DESC
                    """,
                    (memory_id, f'%"{memory_id}"%'),
                ).fetchall()
            else:
                rows = conn.execute("SELECT * FROM memory_operations ORDER BY created_at DESC").fetchall()
        return [
            MemoryOperationRecord(
                id=r["id"],
                new_memory_id=r["new_memory_id"],
                action=ResolutionAction(r["action"]),
                affected_memory_ids=json.loads(r["affected_memory_ids"] or "[]"),
                explanation=r["explanation"],
                confidence_score=float(r["confidence_score"]),
                created_at=r["created_at"],
            )
            for r in rows
        ]

    # ------------------------------------------------------------------
    # Conflicts
    # ------------------------------------------------------------------
    def create_conflict(
        self,
        memory_a_id: str,
        memory_b_id: str,
        conflict_type: str,
        explanation: str,
        resolution_status: ConflictStatus = ConflictStatus.UNRESOLVED,
    ) -> ConflictRecord:
        record = ConflictRecord(
            id=str(uuid.uuid4()),
            memory_a_id=memory_a_id,
            memory_b_id=memory_b_id,
            conflict_type=conflict_type,
            resolution_status=resolution_status,
            explanation=explanation,
            created_at=_now_iso(),
        )
        with self.db.connection() as conn:
            conn.execute(
                """
                INSERT INTO memory_conflicts (id, memory_a_id, memory_b_id, conflict_type, resolution_status, explanation, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    record.id,
                    record.memory_a_id,
                    record.memory_b_id,
                    record.conflict_type,
                    record.resolution_status.value,
                    record.explanation,
                    record.created_at,
                ),
            )
        return record

    def get_conflict(self, conflict_id: str) -> Optional[ConflictRecord]:
        with self.db.connection() as conn:
            row = conn.execute("SELECT * FROM memory_conflicts WHERE id = ?", (conflict_id,)).fetchone()
        return self._row_to_conflict(row) if row else None

    def list_conflicts(self, status: Optional[str] = None) -> List[ConflictRecord]:
        with self.db.connection() as conn:
            if status:
                rows = conn.execute(
                    "SELECT * FROM memory_conflicts WHERE UPPER(resolution_status) = UPPER(?) ORDER BY created_at DESC",
                    (status,),
                ).fetchall()
            else:
                rows = conn.execute("SELECT * FROM memory_conflicts ORDER BY created_at DESC").fetchall()
        return [self._row_to_conflict(r) for r in rows]

    def update_conflict_status(
        self,
        conflict_id: str,
        status: ConflictStatus,
        explanation: Optional[str] = None,
    ) -> Optional[ConflictRecord]:
        with self.db.connection() as conn:
            if explanation is not None:
                conn.execute(
                    "UPDATE memory_conflicts SET resolution_status = ?, explanation = ? WHERE id = ?",
                    (status.value, explanation, conflict_id),
                )
            else:
                conn.execute(
                    "UPDATE memory_conflicts SET resolution_status = ? WHERE id = ?",
                    (status.value, conflict_id),
                )
        return self.get_conflict(conflict_id)

    @staticmethod
    def _row_to_conflict(row: Any) -> ConflictRecord:
        return ConflictRecord(
            id=row["id"],
            memory_a_id=row["memory_a_id"],
            memory_b_id=row["memory_b_id"],
            conflict_type=row["conflict_type"],
            resolution_status=ConflictStatus(row["resolution_status"]),
            explanation=row["explanation"],
            created_at=row["created_at"],
        )

    # ------------------------------------------------------------------
    # Retrieval Logs & Analytics
    # ------------------------------------------------------------------
    def log_retrieval(
        self,
        query_text: str,
        as_of: Optional[str],
        context: Optional[str],
        retrieved_count: int,
        latency_ms: float,
    ) -> None:
        with self.db.connection() as conn:
            conn.execute(
                """
                INSERT INTO retrieval_logs (id, query_text, as_of, context, retrieved_count, latency_ms, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    str(uuid.uuid4()),
                    query_text,
                    as_of,
                    context,
                    int(retrieved_count),
                    float(latency_ms),
                    _now_iso(),
                ),
            )

    def get_analytics(self) -> Dict[str, Any]:
        with self.db.connection() as conn:
            total_memories = conn.execute("SELECT COUNT(*) FROM memories").fetchone()[0]
            active_memories = conn.execute(
                "SELECT COUNT(*) FROM memories WHERE status = ?", (MemoryStatus.ACTIVE.value,)
            ).fetchone()[0]
            historical_memories = conn.execute(
                "SELECT COUNT(*) FROM memories WHERE status = ?", (MemoryStatus.HISTORICAL.value,)
            ).fetchone()[0]
            disputed_memories = conn.execute(
                "SELECT COUNT(*) FROM memories WHERE status = ?", (MemoryStatus.DISPUTED.value,)
            ).fetchone()[0]
            uncertain_memories = conn.execute(
                "SELECT COUNT(*) FROM memories WHERE status = ?", (MemoryStatus.UNCERTAIN.value,)
            ).fetchone()[0]
            total_entities = conn.execute("SELECT COUNT(*) FROM entities").fetchone()[0]
            total_sources = conn.execute("SELECT COUNT(*) FROM sources").fetchone()[0]
            unresolved_conflicts = conn.execute(
                "SELECT COUNT(*) FROM memory_conflicts WHERE resolution_status = ?",
                (ConflictStatus.UNRESOLVED.value,),
            ).fetchone()[0]
            total_conflicts = conn.execute("SELECT COUNT(*) FROM memory_conflicts").fetchone()[0]

            op_rows = conn.execute(
                "SELECT action, COUNT(*) AS cnt FROM memory_operations GROUP BY action"
            ).fetchall()
            operations_by_action = {r["action"]: r["cnt"] for r in op_rows}

            ret_row = conn.execute(
                """
                SELECT
                    COUNT(*) AS total_queries,
                    COALESCE(AVG(retrieved_count), 0.0) AS avg_retrieved,
                    COALESCE(AVG(latency_ms), 0.0) AS avg_latency_ms
                FROM retrieval_logs
                """
            ).fetchone()

        return {
            "total_memories": total_memories,
            "active_memories": active_memories,
            "historical_memories": historical_memories,
            "disputed_memories": disputed_memories,
            "uncertain_memories": uncertain_memories,
            "total_entities": total_entities,
            "total_sources": total_sources,
            "unresolved_conflicts": unresolved_conflicts,
            "total_conflicts": total_conflicts,
            "memory_updates": operations_by_action.get(ResolutionAction.UPDATE.value, 0),
            "operations_by_action": operations_by_action,
            "retrieval_statistics": {
                "total_queries": ret_row["total_queries"],
                "avg_retrieved_memories": round(float(ret_row["avg_retrieved"]), 2),
                "avg_latency_ms": round(float(ret_row["avg_latency_ms"]), 2),
            },
        }

    # ------------------------------------------------------------------
    # Persistent Chat Conversations & Messages
    # ------------------------------------------------------------------
    def create_conversation(
        self,
        title: Optional[str] = None,
        conversation_id: Optional[str] = None,
    ) -> ChatConversationRecord:
        now = _now_iso()
        clean_title = (title or "").strip() or "New Conversation"
        record = ChatConversationRecord(
            id=conversation_id or str(uuid.uuid4()),
            title=clean_title[:120],
            created_at=now,
            updated_at=now,
            message_count=0,
            last_message_preview=None,
        )
        with self.db.connection() as conn:
            conn.execute(
                """
                INSERT INTO chat_conversations (id, title, created_at, updated_at)
                VALUES (?, ?, ?, ?)
                """,
                (record.id, record.title, record.created_at, record.updated_at),
            )
        return record

    def get_conversation(self, conversation_id: str) -> Optional[ChatConversationRecord]:
        with self.db.connection() as conn:
            row = conn.execute(
                """
                SELECT
                    c.*,
                    (SELECT COUNT(*) FROM chat_messages m WHERE m.conversation_id = c.id) AS message_count,
                    (
                        SELECT m.question FROM chat_messages m
                        WHERE m.conversation_id = c.id
                        ORDER BY m.created_at DESC, m.rowid DESC
                        LIMIT 1
                    ) AS last_message_preview
                FROM chat_conversations c
                WHERE c.id = ?
                """,
                (conversation_id,),
            ).fetchone()
        return self._row_to_conversation(row) if row else None

    def list_conversations(self, limit: int = 100) -> List[ChatConversationRecord]:
        with self.db.connection() as conn:
            rows = conn.execute(
                """
                SELECT
                    c.*,
                    (SELECT COUNT(*) FROM chat_messages m WHERE m.conversation_id = c.id) AS message_count,
                    (
                        SELECT m.question FROM chat_messages m
                        WHERE m.conversation_id = c.id
                        ORDER BY m.created_at DESC, m.rowid DESC
                        LIMIT 1
                    ) AS last_message_preview
                FROM chat_conversations c
                ORDER BY c.updated_at DESC, c.rowid DESC
                LIMIT ?
                """,
                (int(limit),),
            ).fetchall()
        return [self._row_to_conversation(r) for r in rows]

    def rename_conversation(self, conversation_id: str, title: str) -> Optional[ChatConversationRecord]:
        clean_title = title.strip()[:120]
        now = _now_iso()
        with self.db.connection() as conn:
            cur = conn.execute(
                "UPDATE chat_conversations SET title = ?, updated_at = ? WHERE id = ?",
                (clean_title, now, conversation_id),
            )
            if cur.rowcount == 0:
                return None
        return self.get_conversation(conversation_id)

    def delete_conversation(self, conversation_id: str) -> bool:
        with self.db.connection() as conn:
            cur = conn.execute(
                "DELETE FROM chat_conversations WHERE id = ?",
                (conversation_id,),
            )
            return cur.rowcount > 0

    def add_chat_message(
        self,
        conversation_id: str,
        question: str,
        as_of: Optional[str],
        context: Optional[str],
        response: Dict[str, Any],
        message_id: Optional[str] = None,
    ) -> Optional[ChatMessageRecord]:
        now = _now_iso()
        record = ChatMessageRecord(
            id=message_id or str(uuid.uuid4()),
            conversation_id=conversation_id,
            question=question,
            as_of=as_of,
            context=context,
            answer=str(response.get("answer") or ""),
            answerable=bool(response.get("answerable", False)),
            confidence=float(response.get("confidence") or 0.0),
            response=response,
            created_at=now,
        )
        with self.db.transaction() as conn:
            conv_row = conn.execute(
                "SELECT id, title FROM chat_conversations WHERE id = ?",
                (conversation_id,),
            ).fetchone()
            if not conv_row:
                return None

            existing_count = conn.execute(
                "SELECT COUNT(*) FROM chat_messages WHERE conversation_id = ?",
                (conversation_id,),
            ).fetchone()[0]

            conn.execute(
                """
                INSERT INTO chat_messages
                (id, conversation_id, question, as_of, context, answer, answerable, confidence, response_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    record.id,
                    record.conversation_id,
                    record.question,
                    record.as_of,
                    record.context,
                    record.answer,
                    1 if record.answerable else 0,
                    record.confidence,
                    json.dumps(record.response),
                    record.created_at,
                ),
            )

            next_title = conv_row["title"]
            if existing_count == 0 and (not next_title or next_title == "New Conversation"):
                next_title = _derive_conversation_title(question)

            conn.execute(
                "UPDATE chat_conversations SET title = ?, updated_at = ? WHERE id = ?",
                (next_title, now, conversation_id),
            )
        return record

    def list_chat_messages(self, conversation_id: str) -> List[ChatMessageRecord]:
        with self.db.connection() as conn:
            rows = conn.execute(
                """
                SELECT * FROM chat_messages
                WHERE conversation_id = ?
                ORDER BY created_at ASC, rowid ASC
                """,
                (conversation_id,),
            ).fetchall()
        return [self._row_to_chat_message(r) for r in rows]

    @staticmethod
    def _row_to_conversation(row: Any) -> ChatConversationRecord:
        return ChatConversationRecord(
            id=row["id"],
            title=row["title"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
            message_count=int(row["message_count"] or 0),
            last_message_preview=row["last_message_preview"],
        )

    @staticmethod
    def _row_to_chat_message(row: Any) -> ChatMessageRecord:
        return ChatMessageRecord(
            id=row["id"],
            conversation_id=row["conversation_id"],
            question=row["question"],
            as_of=row["as_of"],
            context=row["context"],
            answer=row["answer"],
            answerable=bool(row["answerable"]),
            confidence=float(row["confidence"]),
            response=json.loads(row["response_json"] or "{}"),
            created_at=row["created_at"],
        )
