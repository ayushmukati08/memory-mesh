"""Repeatable initializer for the separate Project Atlas live demonstration database."""

from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path
from typing import Any, Dict

from backend.app import create_app

ROOT_DIR = Path(__file__).resolve().parents[2]
PROTECTED_PRIMARY_DB = (ROOT_DIR / "memorymesh.db").resolve()

DEFAULT_DEMO_DB = ROOT_DIR / "data" / "demo_atlas.db"
DEFAULT_DEMO_FAISS = ROOT_DIR / "data" / "demo_atlas_faiss"

ATLAS_INITIAL_TEXT = (
    "Project Atlas uses Python as its primary programming language. "
    "It uses PostgreSQL as its database. "
    "The backend framework is Flask. "
    "Rahul is the project lead."
)
ATLAS_SOURCE_TYPE = "official_report"
ATLAS_SOURCE_NAME = "Atlas Kickoff Note"


def _resolve_repo_path(raw: str | Path) -> Path:
    p = Path(raw)
    return p if p.is_absolute() else (ROOT_DIR / p).resolve()


def _safe_remove_db(db_path: Path) -> None:
    for suffix in ("", "-wal", "-shm"):
        candidate = Path(f"{db_path}{suffix}")
        if candidate.exists():
            candidate.unlink()


def init_atlas_demo(
    db_path: str | Path = DEFAULT_DEMO_DB,
    faiss_dir: str | Path = DEFAULT_DEMO_FAISS,
    reset: bool = False,
    use_live_llm: bool = True,
    use_transformer_embeddings: bool = True,
) -> Dict[str, Any]:
    """Initialize (or idempotently verify) the isolated Project Atlas demo DB."""
    resolved_db = _resolve_repo_path(db_path).resolve()
    resolved_faiss = _resolve_repo_path(faiss_dir).resolve()

    if resolved_db == PROTECTED_PRIMARY_DB:
        raise ValueError(
            "Refusing to modify primary memorymesh.db; specify a separate demo DB path."
        )

    if reset:
        _safe_remove_db(resolved_db)
        if resolved_faiss.exists():
            shutil.rmtree(resolved_faiss, ignore_errors=True)

    resolved_db.parent.mkdir(parents=True, exist_ok=True)
    resolved_faiss.mkdir(parents=True, exist_ok=True)

    overrides: Dict[str, Any] = {
        "database_url": f"sqlite:///{resolved_db.as_posix()}",
        "faiss_index_path": str(resolved_faiss),
    }
    if not use_live_llm:
        overrides["gemini_api_key"] = ""

    app = create_app(
        config_overrides=overrides,
        use_transformer_embeddings=use_transformer_embeddings,
    )
    services = app.extensions["memorymesh"]
    repo = services["repo"]
    memory_service = services["memory_service"]
    provider = services["provider"]

    existing_entities = repo.list_entities()
    existing_memories = repo.list_memories()
    if not reset and existing_entities and existing_memories:
        has_atlas = any(e.canonical_name.lower() == "project atlas" for e in existing_entities)
        if has_atlas:
            analytics = repo.get_analytics()
            return {
                "status": "already_initialized",
                "database": str(resolved_db),
                "faiss_index": str(resolved_faiss),
                "llm_enabled": provider.llm_enabled,
                "entities": len(existing_entities),
                "memories": len(existing_memories),
                "analytics": analytics,
            }

    result = memory_service.ingest_text(
        content=ATLAS_INITIAL_TEXT,
        source_type=ATLAS_SOURCE_TYPE,
        source_name=ATLAS_SOURCE_NAME,
    )
    analytics = repo.get_analytics()

    return {
        "status": "initialized",
        "database": str(resolved_db),
        "faiss_index": str(resolved_faiss),
        "llm_enabled": provider.llm_enabled,
        "action": result.get("action"),
        "extracted_count": len(result.get("extracted_facts", [])),
        "analytics": analytics,
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Initialize a repeatable Project Atlas demo database without modifying memorymesh.db."
    )
    parser.add_argument(
        "--db-path",
        default=str(DEFAULT_DEMO_DB),
        help="Target SQLite file for the demo database (default: data/demo_atlas.db).",
    )
    parser.add_argument(
        "--faiss-dir",
        default=str(DEFAULT_DEMO_FAISS),
        help="Target FAISS directory for the demo database (default: data/demo_atlas_faiss).",
    )
    parser.add_argument(
        "--reset",
        action="store_true",
        help="Delete and recreate the demo database and FAISS index before seeding.",
    )
    parser.add_argument(
        "--offline-rule-engine",
        action="store_true",
        help="Seed using the deterministic offline rule engine instead of Gemini.",
    )
    args = parser.parse_args()

    summary = init_atlas_demo(
        db_path=args.db_path,
        faiss_dir=args.faiss_dir,
        reset=args.reset,
        use_live_llm=not args.offline_rule_engine,
        use_transformer_embeddings=not args.offline_rule_engine,
    )
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
