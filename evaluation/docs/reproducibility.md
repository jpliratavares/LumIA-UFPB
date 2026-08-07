# Benchmark Reproducibility

## Run Command

```bash
python -m evaluation.runner.benchmark_runner --lumia-version local-dev
```

Optional arguments:

```bash
python -m evaluation.runner.benchmark_runner \
  --dataset evaluation/benchmark/dataset \
  --output-root evaluation/reports \
  --store evaluation/reports/benchmark.sqlite3 \
  --lumia-version local-dev
```

## Outputs

Each run writes:

- `evaluation/reports/latest.json`
- `evaluation/reports/runs/<run_id>/benchmark_report.json`
- `evaluation/reports/runs/<run_id>/benchmark_report.md`
- `evaluation/reports/runs/<run_id>/metrics.json`
- `evaluation/reports/benchmark.sqlite3`

The SQLite file is local runtime state and is ignored by git.

## Version Metadata

Each run records:

- benchmark version
- model
- methodology version
- prompt version
- LumIA version
- dataset hash
- git commit when available
- timestamp
- duration

## Important Limitation

When no LLM key is available, the production classifier falls back to a
conservative heuristic that predicts only DOK 1 or DOK 2. Benchmark results must
therefore be interpreted together with `classification_source`.

