# MemoryMesh Datasets

This folder separates generated synthetic benchmarks, curated evaluation scenarios, and optional external public benchmarks.

## 1. Automated Synthetic Conflict & Temporal Dataset

Generate ~390–420 sequential memory events and 120 Q&A evaluation scenarios with entity-grouped 70% / 15% / 15% splits (`dev`, `val`, `test`) so no entity leaks across splits:

```bash
python -m backend.scripts.generate_dataset
```

Outputs:
- `datasets/generated/dev_events.json`
- `datasets/generated/val_events.json`
- `datasets/generated/test_events.json`
- `datasets/generated/all_events.json`
- `datasets/evaluation/qa_scenarios.json`

Run the evaluation benchmark on the held-out `test` split:

```bash
python -m backend.scripts.evaluate_memory --split test
```

## 2. Public Benchmark: LongMemEval (Optional External Evaluation)

- Upstream repository: https://github.com/xiaowu0162/LongMemEval
- Cleaned Hugging Face dataset (MIT License): https://huggingface.co/datasets/xiaowu0162/longmemeval-cleaned

Recommended subsets:
- **Oracle (~15 MB):** Quick smoke testing.
- **S Cleaned (~277 MB):** Select 50–100 instances covering `knowledge-update`, `temporal-reasoning`, `multi-session`, and `abstention`.
- Avoid loading the entire **M Cleaned (2.74 GB)** split for local prototype evaluation.

Keep downloaded external files in `datasets/external/` (gitignored) and ingest a small subset via:

```bash
python -m backend.scripts.load_dataset --mode longmemeval --path datasets/external/longmemeval_oracle.json --limit 20
```

> **Note:** Keep public benchmark results (LongMemEval) separate from synthetic conflict-resolution metrics.
