"""Experiment: Conflict-resolution classification metrics (ADD, UPDATE, COEXIST, FLAG)."""

from __future__ import annotations

import json
from backend.scripts.evaluate_memory import run_evaluation

if __name__ == "__main__":
    res = run_evaluation(split="test")
    print(json.dumps({"split": res["split"], "resolution_metrics": res["resolution_metrics"]}, indent=2))
