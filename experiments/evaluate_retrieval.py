"""Experiment: Retrieval Recall@5 and Provenance attribution metrics."""

from __future__ import annotations

import json
from backend.scripts.evaluate_memory import run_evaluation

if __name__ == "__main__":
    res = run_evaluation(split="test")
    print(
        json.dumps(
            {
                "split": res["split"],
                "retrieval_metrics": res["retrieval_metrics"],
                "provenance_metrics": res["provenance_metrics"],
            },
            indent=2,
        )
    )
