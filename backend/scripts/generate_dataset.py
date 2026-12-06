"""Automated synthetic dataset generator for MemoryMesh conflict & temporal benchmarks.

Generates ~400 sequential memory events across 6 scenario classes with entity-grouped
70% dev / 15% validation / 15% test splits plus 120 Q&A evaluation scenarios.
"""

from __future__ import annotations

import json
import random
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List


ROOT_DIR = Path(__file__).resolve().parents[2]
GENERATED_DIR = ROOT_DIR / "datasets" / "generated"
EVAL_DIR = ROOT_DIR / "datasets" / "evaluation"


def _iso_date(base: datetime, offset_days: int) -> str:
    return (base + timedelta(days=offset_days)).date().isoformat()


def _iso_ts(base: datetime, offset_days: int, hour: int = 10) -> str:
    dt = (base + timedelta(days=offset_days)).replace(hour=hour, minute=0, second=0, microsecond=0, tzinfo=timezone.utc)
    return dt.isoformat()


def generate_synthetic_dataset(seed: int = 42) -> Dict[str, Any]:
    rng = random.Random(seed)
    GENERATED_DIR.mkdir(parents=True, exist_ok=True)
    EVAL_DIR.mkdir(parents=True, exist_ok=True)

    base_date = datetime(2026, 1, 1, tzinfo=timezone.utc)

    # Create 60 distinct entity groups to prevent cross-split leakage
    entity_groups: List[Dict[str, Any]] = []
    domains = [
        ("Service", "service", "python_version", ["3.10", "3.11", "3.12", "3.13"], ["production", "staging"]),
        ("Cluster", "server", "deployment_region", ["Mumbai", "Delhi", "Singapore", "Frankfurt"], ["production", "dr_backup"]),
        ("Node", "server", "operating_system", ["Ubuntu 22.04", "Ubuntu 24.04", "Debian 12", "Alpine 3.19"], ["production", "development"]),
        ("App", "service", "database", ["PostgreSQL 15", "PostgreSQL 16", "SQLite 3.45", "MySQL 8.0"], ["production", "testing"]),
        ("Engineer", "person", "employer", ["Acme Corp", "Globex", "Initech", "Umbrella Labs"], ["consultant", "full_time"]),
    ]

    for idx in range(60):
        prefix, etype, attr, vals, contexts = domains[idx % len(domains)]
        entity_name = f"{prefix}-{idx + 101}"
        entity_groups.append(
            {
                "group_id": f"grp-{idx + 1}",
                "entity": entity_name,
                "entity_type": etype,
                "attribute": attr,
                "values": vals,
                "contexts": contexts,
            }
        )

    rng.shuffle(entity_groups)
    n_dev = int(len(entity_groups) * 0.70)      # 42 groups (~280 events)
    n_val = int(len(entity_groups) * 0.15)      # 9 groups (~60 events)
    split_map = {}
    for i, grp in enumerate(entity_groups):
        if i < n_dev:
            split = "dev"
        elif i < n_dev + n_val:
            split = "val"
        else:
            split = "test"
        split_map[grp["group_id"]] = split

    all_events: List[Dict[str, Any]] = []
    qa_scenarios: List[Dict[str, Any]] = []

    # Generate ~7 events per entity group -> 420 events total covering all 6 scenario classes
    for grp in entity_groups:
        ent = grp["entity"]
        etype = grp["entity_type"]
        attr = grp["attribute"]
        v0, v1, v2, v3 = grp["values"]
        ctx_a, ctx_b = grp["contexts"]
        split = split_map[grp["group_id"]]
        day_cursor = rng.randint(1, 20)

        # 1. New information (ADD)
        d1 = _iso_date(base_date, day_cursor)
        all_events.append({
            "event_id": str(uuid.uuid4()),
            "group_id": grp["group_id"],
            "split": split,
            "scenario": "new_information",
            "entity": ent,
            "entity_type": etype,
            "attribute": attr,
            "value": v0,
            "previous_value": None,
            "context": ctx_a,
            "observed_at": _iso_ts(base_date, day_cursor + 1),
            "valid_from": d1,
            "valid_to": None,
            "is_explicit_update": False,
            "is_historical": False,
            "is_uncertain": False,
            "source_id": f"src-{uuid.uuid4().hex[:8]}",
            "source_type": "deployment_report",
            "statement": f"{ent} uses {v0} in {ctx_a} starting {d1}.",
            "expected_relation": "UNRELATED",
            "expected_action": "ADD",
        })

        # 2. Duplicate corroboration (COEXIST)
        all_events.append({
            "event_id": str(uuid.uuid4()),
            "group_id": grp["group_id"],
            "split": split,
            "scenario": "duplicate",
            "entity": ent,
            "entity_type": etype,
            "attribute": attr,
            "value": v0,
            "previous_value": None,
            "context": ctx_a,
            "observed_at": _iso_ts(base_date, day_cursor + 3),
            "valid_from": d1,
            "valid_to": None,
            "is_explicit_update": False,
            "is_historical": False,
            "is_uncertain": False,
            "source_id": f"src-{uuid.uuid4().hex[:8]}",
            "source_type": "official_report",
            "statement": f"{ent} uses {v0} in {ctx_a}.",
            "expected_relation": "SAME_FACT",
            "expected_action": "COEXIST",
        })

        # 3. Explicit update (UPDATE)
        d2 = _iso_date(base_date, day_cursor + 30)
        all_events.append({
            "event_id": str(uuid.uuid4()),
            "group_id": grp["group_id"],
            "split": split,
            "scenario": "updated_fact",
            "entity": ent,
            "entity_type": etype,
            "attribute": attr,
            "value": v1,
            "previous_value": v0,
            "context": ctx_a,
            "observed_at": _iso_ts(base_date, day_cursor + 31),
            "valid_from": d2,
            "valid_to": None,
            "is_explicit_update": True,
            "is_historical": False,
            "is_uncertain": False,
            "source_id": f"src-{uuid.uuid4().hex[:8]}",
            "source_type": "deployment_report",
            "statement": f"{ent} migrated from {v0} to {v1} in {ctx_a} on {d2}.",
            "expected_relation": "UPDATE",
            "expected_action": "UPDATE",
        })

        # 4. Context-dependent fact (COEXIST)
        all_events.append({
            "event_id": str(uuid.uuid4()),
            "group_id": grp["group_id"],
            "split": split,
            "scenario": "context_dependent",
            "entity": ent,
            "entity_type": etype,
            "attribute": attr,
            "value": v2,
            "previous_value": None,
            "context": ctx_b,
            "observed_at": _iso_ts(base_date, day_cursor + 35),
            "valid_from": _iso_date(base_date, day_cursor + 35),
            "valid_to": None,
            "is_explicit_update": False,
            "is_historical": False,
            "is_uncertain": False,
            "source_id": f"src-{uuid.uuid4().hex[:8]}",
            "source_type": "user_input",
            "statement": f"{ent} uses {v2} in {ctx_b}.",
            "expected_relation": "CONTEXT_DIFFERENCE",
            "expected_action": "COEXIST",
        })

        # 5. Direct contradiction in ctx_b without update evidence (FLAG)
        all_events.append({
            "event_id": str(uuid.uuid4()),
            "group_id": grp["group_id"],
            "split": split,
            "scenario": "direct_contradiction",
            "entity": ent,
            "entity_type": etype,
            "attribute": attr,
            "value": v3,
            "previous_value": None,
            "context": ctx_b,
            "observed_at": _iso_ts(base_date, day_cursor + 40),
            "valid_from": None,
            "valid_to": None,
            "is_explicit_update": False,
            "is_historical": False,
            "is_uncertain": False,
            "source_id": f"src-{uuid.uuid4().hex[:8]}",
            "source_type": "external_reference",
            "statement": f"{ent} uses {v3} in {ctx_b}.",
            "expected_relation": "CONTRADICTION",
            "expected_action": "FLAG",
        })

        # 6. Uncertain claim against ctx_a (FLAG)
        all_events.append({
            "event_id": str(uuid.uuid4()),
            "group_id": grp["group_id"],
            "split": split,
            "scenario": "uncertain_information",
            "entity": ent,
            "entity_type": etype,
            "attribute": attr,
            "value": v3,
            "previous_value": None,
            "context": ctx_a,
            "observed_at": _iso_ts(base_date, day_cursor + 45),
            "valid_from": None,
            "valid_to": None,
            "is_explicit_update": False,
            "is_historical": False,
            "is_uncertain": True,
            "source_id": f"src-{uuid.uuid4().hex[:8]}",
            "source_type": "conversation",
            "statement": f"Maybe {ent} uses {v3} in {ctx_a}.",
            "expected_relation": "UNCERTAIN",
            "expected_action": "FLAG",
        })

        # 7. Second explicit update on a subset to reach ~400+ events
        if int(grp["group_id"].split("-")[1]) % 2 == 0:
            d3 = _iso_date(base_date, day_cursor + 60)
            all_events.append({
                "event_id": str(uuid.uuid4()),
                "group_id": grp["group_id"],
                "split": split,
                "scenario": "updated_fact",
                "entity": ent,
                "entity_type": etype,
                "attribute": attr,
                "value": v2,
                "previous_value": v1,
                "context": ctx_a,
                "observed_at": _iso_ts(base_date, day_cursor + 61),
                "valid_from": d3,
                "valid_to": None,
                "is_explicit_update": True,
                "is_historical": False,
                "is_uncertain": False,
                "source_id": f"src-{uuid.uuid4().hex[:8]}",
                "source_type": "deployment_report",
                "statement": f"{ent} upgraded from {v1} to {v2} in {ctx_a} on {d3}.",
                "expected_relation": "UPDATE",
                "expected_action": "UPDATE",
            })
            current_expected_a = v2
        else:
            current_expected_a = v1

        # Evaluation QA scenarios per group (current + historical) -> 120 scenarios
        qa_scenarios.append({
            "scenario_id": str(uuid.uuid4()),
            "split": split,
            "query_type": "current",
            "entity": ent,
            "attribute": attr,
            "context": ctx_a,
            "as_of": None,
            "question": f"What {attr.replace('_', ' ')} does {ent} currently use in {ctx_a}?",
            "expected_value": current_expected_a,
        })
        qa_scenarios.append({
            "scenario_id": str(uuid.uuid4()),
            "split": split,
            "query_type": "historical",
            "entity": ent,
            "attribute": attr,
            "context": ctx_a,
            "as_of": _iso_date(base_date, day_cursor + 15),
            "question": f"What {attr.replace('_', ' ')} did {ent} use in {ctx_a} on {_iso_date(base_date, day_cursor + 15)}?",
            "expected_value": v0,
        })

    # Write splits
    by_split = {"dev": [], "val": [], "test": []}
    for ev in all_events:
        by_split[ev["split"]].append(ev)

    for split_name, rows in by_split.items():
        out_path = GENERATED_DIR / f"{split_name}_events.json"
        out_path.write_text(json.dumps(rows, indent=2), encoding="utf-8")

    (GENERATED_DIR / "all_events.json").write_text(json.dumps(all_events, indent=2), encoding="utf-8")
    (EVAL_DIR / "qa_scenarios.json").write_text(json.dumps(qa_scenarios, indent=2), encoding="utf-8")

    summary = {
        "total_events": len(all_events),
        "dev_events": len(by_split["dev"]),
        "val_events": len(by_split["val"]),
        "test_events": len(by_split["test"]),
        "qa_scenarios": len(qa_scenarios),
    }
    return summary


if __name__ == "__main__":
    stats = generate_synthetic_dataset()
    print(json.dumps(stats, indent=2))
