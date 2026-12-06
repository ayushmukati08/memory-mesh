"""SQLite database initialization and connection management."""

from __future__ import annotations

import sqlite3
import threading
from contextlib import contextmanager
from typing import Iterator


SCHEMA_SQL = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS entities (
    id TEXT PRIMARY KEY,
    canonical_name TEXT NOT NULL,
    entity_type TEXT NOT NULL DEFAULT 'general',
    aliases TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sources (
    id TEXT PRIMARY KEY,
    source_type TEXT NOT NULL,
    source_name TEXT NOT NULL,
    original_content TEXT NOT NULL,
    source_timestamp TEXT NOT NULL,
    reliability_metadata TEXT NOT NULL DEFAULT '{}'
);

CREATE TABLE IF NOT EXISTS memories (
    id TEXT PRIMARY KEY,
    entity_id TEXT NOT NULL,
    attribute TEXT NOT NULL,
    value TEXT NOT NULL,
    context TEXT NOT NULL DEFAULT 'general',
    valid_from TEXT,
    valid_to TEXT,
    observed_at TEXT NOT NULL,
    recorded_at TEXT NOT NULL,
    confidence_score REAL NOT NULL,
    status TEXT NOT NULL,
    source_id TEXT NOT NULL,
    confidence_breakdown TEXT DEFAULT '{}',
    FOREIGN KEY (entity_id) REFERENCES entities(id) ON DELETE RESTRICT,
    FOREIGN KEY (source_id) REFERENCES sources(id) ON DELETE RESTRICT
);

CREATE TABLE IF NOT EXISTS memory_relations (
    id TEXT PRIMARY KEY,
    source_memory_id TEXT NOT NULL,
    target_memory_id TEXT NOT NULL,
    relation_type TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY (source_memory_id) REFERENCES memories(id) ON DELETE RESTRICT,
    FOREIGN KEY (target_memory_id) REFERENCES memories(id) ON DELETE RESTRICT
);

CREATE TABLE IF NOT EXISTS memory_operations (
    id TEXT PRIMARY KEY,
    new_memory_id TEXT NOT NULL,
    action TEXT NOT NULL,
    affected_memory_ids TEXT NOT NULL DEFAULT '[]',
    explanation TEXT NOT NULL,
    confidence_score REAL NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY (new_memory_id) REFERENCES memories(id) ON DELETE RESTRICT
);

CREATE TABLE IF NOT EXISTS memory_conflicts (
    id TEXT PRIMARY KEY,
    memory_a_id TEXT NOT NULL,
    memory_b_id TEXT NOT NULL,
    conflict_type TEXT NOT NULL,
    resolution_status TEXT NOT NULL,
    explanation TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY (memory_a_id) REFERENCES memories(id) ON DELETE RESTRICT,
    FOREIGN KEY (memory_b_id) REFERENCES memories(id) ON DELETE RESTRICT
);

CREATE TABLE IF NOT EXISTS retrieval_logs (
    id TEXT PRIMARY KEY,
    query_text TEXT NOT NULL,
    as_of TEXT,
    context TEXT,
    retrieved_count INTEGER NOT NULL DEFAULT 0,
    latency_ms REAL NOT NULL DEFAULT 0.0,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS chat_conversations (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL DEFAULT 'New Conversation',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS chat_messages (
    id TEXT PRIMARY KEY,
    conversation_id TEXT NOT NULL,
    question TEXT NOT NULL,
    as_of TEXT,
    context TEXT,
    answer TEXT NOT NULL,
    answerable INTEGER NOT NULL DEFAULT 0,
    confidence REAL NOT NULL DEFAULT 0.0,
    response_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY (conversation_id) REFERENCES chat_conversations(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_entities_canonical ON entities(canonical_name);
CREATE INDEX IF NOT EXISTS idx_memories_entity_attr ON memories(entity_id, attribute);
CREATE INDEX IF NOT EXISTS idx_memories_status ON memories(status);
CREATE INDEX IF NOT EXISTS idx_memories_context ON memories(context);
CREATE INDEX IF NOT EXISTS idx_memories_validity ON memories(valid_from, valid_to);
CREATE INDEX IF NOT EXISTS idx_relations_source ON memory_relations(source_memory_id);
CREATE INDEX IF NOT EXISTS idx_relations_target ON memory_relations(target_memory_id);
CREATE INDEX IF NOT EXISTS idx_conflicts_status ON memory_conflicts(resolution_status);
CREATE INDEX IF NOT EXISTS idx_operations_action ON memory_operations(action);
CREATE INDEX IF NOT EXISTS idx_chat_conversations_updated ON chat_conversations(updated_at DESC);
CREATE INDEX IF NOT EXISTS idx_chat_messages_conv_created ON chat_messages(conversation_id, created_at ASC);
"""


class Database:
    """Thread-safe SQLite database wrapper."""

    def __init__(self, sqlite_path: str) -> None:
        self.sqlite_path = sqlite_path
        self._lock = threading.RLock()
        self._memory_conn: sqlite3.Connection | None = None
        self._tx_conn: sqlite3.Connection | None = None
        self._tx_depth: int = 0
        if self.sqlite_path == ":memory:":
            self._memory_conn = self._create_connection()
        self.initialize()

    def _create_connection(self) -> sqlite3.Connection:
        conn = sqlite3.connect(
            self.sqlite_path,
            check_same_thread=False,
            timeout=30.0,
        )
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        if self.sqlite_path != ":memory:":
            conn.execute("PRAGMA journal_mode = WAL;")
        return conn

    @contextmanager
    def connection(self) -> Iterator[sqlite3.Connection]:
        with self._lock:
            if self._tx_conn is not None:
                yield self._tx_conn
                return
            if self._memory_conn is not None:
                conn = self._memory_conn
                try:
                    yield conn
                    conn.commit()
                except Exception:
                    conn.rollback()
                    raise
            else:
                conn = self._create_connection()
                try:
                    yield conn
                    conn.commit()
                except Exception:
                    conn.rollback()
                    raise
                finally:
                    conn.close()

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        """Run a multi-step SQLite unit of work atomically with savepoint nesting."""
        with self._lock:
            if self._tx_depth > 0 and self._tx_conn is not None:
                sp_name = f"mm_sp_{self._tx_depth}"
                self._tx_depth += 1
                self._tx_conn.execute(f"SAVEPOINT {sp_name}")
                try:
                    yield self._tx_conn
                    self._tx_conn.execute(f"RELEASE SAVEPOINT {sp_name}")
                except Exception:
                    self._tx_conn.execute(f"ROLLBACK TO SAVEPOINT {sp_name}")
                    self._tx_conn.execute(f"RELEASE SAVEPOINT {sp_name}")
                    raise
                finally:
                    self._tx_depth -= 1
                return

            is_memory = self._memory_conn is not None
            conn = self._memory_conn if is_memory else self._create_connection()
            assert conn is not None
            self._tx_conn = conn
            self._tx_depth = 1
            try:
                if not conn.in_transaction:
                    conn.execute("BEGIN")
                yield conn
                conn.commit()
            except Exception:
                conn.rollback()
                raise
            finally:
                self._tx_depth = 0
                self._tx_conn = None
                if not is_memory:
                    conn.close()

    def initialize(self) -> None:
        with self.connection() as conn:
            conn.executescript(SCHEMA_SQL)

    def close(self) -> None:
        with self._lock:
            if self._memory_conn is not None:
                self._memory_conn.close()
                self._memory_conn = None
