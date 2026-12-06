from pathlib import Path
import pytest

from backend.scripts.init_atlas_demo import (
    ATLAS_SOURCE_NAME,
    PROTECTED_PRIMARY_DB,
    init_atlas_demo,
)


def test_init_atlas_demo_repeatable_and_isolated(tmp_path: Path):
    demo_db = tmp_path / "demo_atlas.db"
    demo_faiss = tmp_path / "demo_atlas_faiss"

    first = init_atlas_demo(
        db_path=demo_db,
        faiss_dir=demo_faiss,
        reset=True,
        use_live_llm=False,
        use_transformer_embeddings=False,
    )
    assert first["status"] == "initialized"
    assert first["extracted_count"] == 4
    assert first["analytics"]["total_entities"] == 1
    assert first["analytics"]["total_memories"] == 4
    assert first["analytics"]["unresolved_conflicts"] == 0

    # Re-running without --reset must be idempotent and never duplicate entities or memories
    second = init_atlas_demo(
        db_path=demo_db,
        faiss_dir=demo_faiss,
        reset=False,
        use_live_llm=False,
        use_transformer_embeddings=False,
    )
    assert second["status"] == "already_initialized"
    assert second["entities"] == 1
    assert second["memories"] == 4

    # Re-running with --reset rebuilds cleanly
    third = init_atlas_demo(
        db_path=demo_db,
        faiss_dir=demo_faiss,
        reset=True,
        use_live_llm=False,
        use_transformer_embeddings=False,
    )
    assert third["status"] == "initialized"
    assert third["analytics"]["total_memories"] == 4
    assert ATLAS_SOURCE_NAME == "Atlas Kickoff Note"


def test_init_atlas_demo_refuses_primary_db(tmp_path: Path):
    with pytest.raises(ValueError, match="Refusing to modify primary memorymesh.db"):
        init_atlas_demo(
            db_path=PROTECTED_PRIMARY_DB,
            faiss_dir=tmp_path / "faiss",
            reset=False,
            use_live_llm=False,
            use_transformer_embeddings=False,
        )
