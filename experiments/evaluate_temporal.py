"""Experiment: Temporal accuracy benchmark (current vs historical queries)."""

from __future__ import annotations

import json
from backend.scripts.evaluate_memory import run_evaluation

if __name__ == "__main__":
    res = run_evaluation(split="test")
    print(json.dumps({"split": res["split"], "temporal_metrics": res["temporal_metrics"]}, indent=2))
