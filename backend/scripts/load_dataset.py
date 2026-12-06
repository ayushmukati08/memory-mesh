"""Dataset loader for synthetic events and LongMemEval subsets."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Dict, List

from backend.app import create_app
from backend.models.memory import ExtractedFact


def load_synthetic_events(json_path: Path, app=None, limit: int | None = None) -> Dict[str, Any]:
    app = app or create_app(use_transformer_embeddings=False)
    ms = app.extensions["memorymesh"]["memory_service"]
    events: List[Dict[str, Any]] = json.loads(json_path.read_text(encoding="utf-8"))
    if limit:
        events = events[:limit]

    loaded = 0
    for ev in events:
        fact = ExtractedFact(
            entity=ev["entity"],
            entity_type=ev.get("entity_type", "general"),
            attribute=ev["attribute"],
            value=ev["value"],
            previous_value=ev.get("previous_value"),
            context=ev.get("context", "general"),
            valid_from=ev.get("valid_from"),
            valid_to=ev.get("valid_to"),
            is_explicit_update=bool(ev.get("is_explicit_update", False)),
            is_historical=bool(ev.get("is_historical", False)),
            is_uncertain=bool(ev.get("is_uncertain", False)),
            raw_clause=ev.get("statement"),
        )
        ms.ingest_structured_fact(
            fact=fact,
            source_type=ev.get("source_type", "imported_dataset"),
            source_name=ev.get("source_id", "Synthetic Dataset"),
            original_content=ev.get("statement"),
            observed_at=ev.get("observed_at"),
            source_id=ev.get("source_id"),
        )
        loaded += 1
    return {"loaded": loaded}


def load_longmemeval_subset(json_path: Path, max_instances: int = 20, app=None) -> Dict[str, Any]:
    """Ingest LongMemEval (Oracle or S cleaned) user turns into MemoryMesh."""
    app = app or create_app(use_transformer_embeddings=False)
    ms = app.extensions["memorymesh"]["memory_service"]
    data = json.loads(json_path.read_text(encoding="utf-8"))
    instances = data[:max_instances]
    ingested_turns = 0

    for inst in instances:
        qid = inst.get("question_id", "lme")
        sessions = inst.get("haystack_sessions", [])
        dates = inst.get("haystack_dates", [])
        for s_idx, session in enumerate(sessions):
            obs_date = dates[s_idx] if s_idx < len(dates) else None
            for turn in session:
                if turn.get("role") == "user" and turn.get("content", "").strip():
                    try:
                        ms.ingest_text(
                            content=turn["content"],
                            source_type="conversation",
                            source_name=f"LongMemEval:{qid}:S{s_idx}",
                            observed_at=obs_date,
                        )
                        ingested_turns += 1
                    except ValueError:
                        continue
    return {"instances": len(instances), "ingested_turns": ingested_turns}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Load MemoryMesh synthetic or LongMemEval dataset.")
    parser.add_argument("--path", required=True, help="Path to JSON dataset file.")
    parser.add_argument("--mode", choices=["synthetic", "longmemeval"], default="synthetic")
    parser.add_argument("--limit", type=int, default=None)
    args = parser.parse_args()

    p = Path(args.path)
    if args.mode == "synthetic":
        print(json.dumps(load_synthetic_events(p, limit=args.limit), indent=2))
    else:
        print(json.dumps(load_longmemeval_subset(p, max_instances=args.limit or 20), indent=2))
