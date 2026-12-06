"""Comprehensive evaluation script for resolution accuracy, temporal QA, retrieval, and provenance."""

from __future__ import annotations

import argparse
import json
import tempfile
from pathlib import Path
from typing import Any, Dict, List

from backend.app import create_app
from backend.models.memory import ExtractedFact
from backend.services.evaluation_service import compute_classification_metrics

ROOT_DIR = Path(__file__).resolve().parents[2]


def run_evaluation(split: str = "test") -> Dict[str, Any]:
    events_path = ROOT_DIR / "datasets" / "generated" / f"{split}_events.json"
    qa_path = ROOT_DIR / "datasets" / "evaluation" / "qa_scenarios.json"
    if not events_path.exists() or not qa_path.exists():
        raise FileNotFoundError("Generated datasets not found. Run generate_dataset.py first.")

    events: List[Dict[str, Any]] = json.loads(events_path.read_text(encoding="utf-8"))
    qa_all: List[Dict[str, Any]] = json.loads(qa_path.read_text(encoding="utf-8"))
    qa_rows = [q for q in qa_all if q["split"] == split]

    with tempfile.TemporaryDirectory() as tmpdir:
        tmp = Path(tmpdir)
        app = create_app(
            config_overrides={
                "database_url": f"sqlite:///{tmp / 'eval.db'}",
                "faiss_index_path": str(tmp / "faiss"),
                "gemini_api_key": "",
            },
            use_transformer_embeddings=False,
        )
        ms = app.extensions["memorymesh"]["memory_service"]
        rs = app.extensions["memorymesh"]["retrieval_service"]

        y_true: List[str] = []
        y_pred: List[str] = []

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
            res = ms.ingest_structured_fact(
                fact=fact,
                source_type=ev.get("source_type", "imported_dataset"),
                source_name=ev.get("source_id", "Eval Source"),
                original_content=ev.get("statement"),
                observed_at=ev.get("observed_at"),
                source_id=ev.get("source_id"),
            )
            y_true.append(ev["expected_action"])
            y_pred.append(res["action"])

        resolution_metrics = compute_classification_metrics(
            y_true=y_true,
            y_pred=y_pred,
            labels=["ADD", "UPDATE", "COEXIST", "FLAG"],
        )

        # Evaluate Temporal & Retrieval QA
        current_correct = 0
        current_total = 0
        historical_correct = 0
        historical_total = 0
        recall_at_5_hits = 0
        total_returned_facts = 0
        facts_with_valid_source = 0

        for q in qa_rows:
            resp = rs.answer_question(
                question=q["question"],
                as_of=q.get("as_of"),
                context=q.get("context"),
            )
            mems = resp.get("memories_used", [])
            top_vals = [m["value"] for m in mems[:5]]
            top1_val = mems[0]["value"] if mems else None
            hit_top1 = top1_val == q["expected_value"] or q["expected_value"] in resp.get("answer", "")
            if q["expected_value"] in top_vals:
                recall_at_5_hits += 1

            for m in mems:
                total_returned_facts += 1
                if m.get("source_id"):
                    facts_with_valid_source += 1

            if q["query_type"] == "current":
                current_total += 1
                if hit_top1:
                    current_correct += 1
            else:
                historical_total += 1
                if hit_top1:
                    historical_correct += 1

        app.extensions["memorymesh"]["db"].close()

    return {
        "split": split,
        "resolution_metrics": resolution_metrics,
        "temporal_metrics": {
            "current_state_accuracy": round(current_correct / max(current_total, 1), 4),
            "historical_state_accuracy": round(historical_correct / max(historical_total, 1), 4),
            "current_samples": current_total,
            "historical_samples": historical_total,
        },
        "retrieval_metrics": {
            "recall_at_5": round(recall_at_5_hits / max(len(qa_rows), 1), 4),
            "total_queries": len(qa_rows),
        },
        "provenance_metrics": {
            "valid_source_attribution_rate": round(
                facts_with_valid_source / max(total_returned_facts, 1), 4
            ),
            "missing_provenance_rate": round(
                1.0 - (facts_with_valid_source / max(total_returned_facts, 1)), 4
            ),
            "total_returned_facts": total_returned_facts,
        },
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Evaluate MemoryMesh on synthetic splits.")
    parser.add_argument("--split", choices=["dev", "val", "test"], default="test")
    args = parser.parse_args()
    report = run_evaluation(split=args.split)
    print(json.dumps(report, indent=2))
