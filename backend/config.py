"""Application configuration with environment validation."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from dotenv import load_dotenv

from backend.providers.gemini_provider import resolve_thinking_level


BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


def _parse_float_threshold(name: str, default: float, min_val: float = 0.0, max_val: float = 1.0) -> float:
    raw = os.getenv(name, "").strip()
    if not raw:
        return default
    try:
        val = float(raw)
    except ValueError as exc:
        raise ValueError(f"Configuration {name} must be a float, got {raw!r}") from exc
    if not (min_val <= val <= max_val):
        raise ValueError(f"Configuration {name} must be between {min_val} and {max_val}, got {val}")
    return val


def _parse_int_positive(name: str, default: int) -> int:
    raw = os.getenv(name, "").strip()
    if not raw:
        return default
    try:
        val = int(raw)
    except ValueError as exc:
        raise ValueError(f"Configuration {name} must be an integer, got {raw!r}") from exc
    if val < 1:
        raise ValueError(f"Configuration {name} must be >= 1, got {val}")
    return val


def _parse_float_positive(name: str, default: float) -> float:
    raw = os.getenv(name, "").strip()
    if not raw:
        return default
    try:
        val = float(raw)
    except ValueError as exc:
        raise ValueError(f"Configuration {name} must be a float, got {raw!r}") from exc
    if val <= 0:
        raise ValueError(f"Configuration {name} must be > 0, got {val}")
    return val


def _resolve_sqlite_path(database_url: str) -> str:
    if database_url == ":memory:" or database_url == "sqlite:///:memory:":
        return ":memory:"
    if database_url.startswith("sqlite:///"):
        rel = database_url[len("sqlite:///"):]
        p = Path(rel)
        if not p.is_absolute():
            p = BASE_DIR / p
        p.parent.mkdir(parents=True, exist_ok=True)
        return str(p)
    return database_url


@dataclass
class Config:
    flask_env: str
    secret_key: str
    database_url: str
    sqlite_path: str
    faiss_index_path: Path
    gemini_api_key: str
    gemini_model: str
    gemini_thinking_level: str
    gemini_request_timeout_seconds: float
    gemini_query_budget_seconds: float
    embedding_model: str
    memory_similarity_threshold: float
    conflict_review_threshold: float
    max_retrieved_memories: int
    max_upload_size_bytes: int

    @classmethod
    def from_env(cls, overrides: dict | None = None) -> "Config":
        overrides = overrides or {}
        flask_env = overrides.get("flask_env") or os.getenv("FLASK_ENV", "development")
        secret_key = overrides.get("secret_key") or os.getenv("SECRET_KEY", "dev-secret-change-in-prod")
        database_url = overrides.get("database_url") or os.getenv("DATABASE_URL", "sqlite:///data/memorymesh.db")
        sqlite_path = _resolve_sqlite_path(database_url)

        faiss_raw = overrides.get("faiss_index_path") or os.getenv("FAISS_INDEX_PATH", "data/faiss_index")
        faiss_path = Path(faiss_raw)
        if not faiss_path.is_absolute():
            faiss_path = BASE_DIR / faiss_path
        faiss_path.mkdir(parents=True, exist_ok=True)

        gemini_api_key = overrides.get("gemini_api_key") if "gemini_api_key" in overrides else os.getenv("GEMINI_API_KEY", "").strip()
        if os.getenv("MEMORYMESH_DISABLE_GEMINI", "").strip().lower() in {"1", "true", "yes"}:
            gemini_api_key = ""
        gemini_model = (overrides.get("gemini_model") or os.getenv("GEMINI_MODEL", "gemini-3.6-flash")).strip() or "gemini-3.6-flash"
        raw_thinking = (
            overrides["gemini_thinking_level"]
            if "gemini_thinking_level" in overrides
            else os.getenv("GEMINI_THINKING_LEVEL")
        )
        gemini_thinking_level = resolve_thinking_level(gemini_model, raw_thinking)
        gemini_request_timeout_seconds = float(
            overrides["gemini_request_timeout_seconds"]
            if "gemini_request_timeout_seconds" in overrides
            else _parse_float_positive("GEMINI_REQUEST_TIMEOUT_SECONDS", 10.0)
        )
        gemini_query_budget_seconds = float(
            overrides["gemini_query_budget_seconds"]
            if "gemini_query_budget_seconds" in overrides
            else _parse_float_positive("GEMINI_QUERY_BUDGET_SECONDS", 24.0)
        )
        embedding_model = overrides.get("embedding_model") or os.getenv("EMBEDDING_MODEL", "sentence-transformers/all-MiniLM-L6-v2").strip()

        sim_thresh = float(
            overrides["memory_similarity_threshold"]
            if "memory_similarity_threshold" in overrides
            else _parse_float_threshold("MEMORY_SIMILARITY_THRESHOLD", 0.72, 0.0, 1.0)
        )
        conf_thresh = float(
            overrides["conflict_review_threshold"]
            if "conflict_review_threshold" in overrides
            else _parse_float_threshold("CONFLICT_REVIEW_THRESHOLD", 0.65, 0.0, 1.0)
        )
        max_ret = int(
            overrides["max_retrieved_memories"]
            if "max_retrieved_memories" in overrides
            else _parse_int_positive("MAX_RETRIEVED_MEMORIES", 10)
        )
        max_upload_mb = float(
            overrides.get("max_upload_size_mb")
            or os.getenv("MAX_UPLOAD_SIZE_MB", "5")
        )
        if max_upload_mb <= 0:
            raise ValueError("MAX_UPLOAD_SIZE_MB must be > 0")

        return cls(
            flask_env=flask_env,
            secret_key=secret_key,
            database_url=database_url,
            sqlite_path=sqlite_path,
            faiss_index_path=faiss_path,
            gemini_api_key=gemini_api_key,
            gemini_model=gemini_model,
            gemini_thinking_level=gemini_thinking_level,
            gemini_request_timeout_seconds=gemini_request_timeout_seconds,
            gemini_query_budget_seconds=gemini_query_budget_seconds,
            embedding_model=embedding_model,
            memory_similarity_threshold=sim_thresh,
            conflict_review_threshold=conf_thresh,
            max_retrieved_memories=max_ret,
            max_upload_size_bytes=int(max_upload_mb * 1024 * 1024),
        )
