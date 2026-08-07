# DOK Benchmark Laboratory Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Complete the permanent scientific evaluation laboratory for the LumIA DOK classifier.

**Architecture:** Extend the existing `evaluation/` package instead of duplicating product DOK logic. Keep benchmark storage separate from `student_interactions`; the runner calls `app.services.dok_service.classify_dok` and persists immutable run/result records plus reproducible reports.

**Tech Stack:** Python stdlib SQLite/JSON, FastAPI routes, existing React/Vite/shadcn frontend, pytest, npm build.

## Global Constraints

- Reuse the production DOK classifier.
- Do not mix benchmark records with `student_interactions`.
- Keep benchmark routes without RBAC per latest user instruction.
- Do not invent literature, pages, human validation or scientific results.
- Synthetic cases must be explicitly marked as synthetic.
- Document limitations and failed/partial results honestly.

---

### Task 1: Durable Benchmark Persistence

**Files:**
- Create: `evaluation/persistence/benchmark_store.py`
- Modify: `evaluation/runner/benchmark_runner.py`
- Test: `apps/api/test_benchmark_evaluation.py`

**Interfaces:**
- Produces: `BenchmarkStore(db_path).init_store()`, `save_report(payload)`, `list_runs()`, `get_run(run_id)`.

- [ ] Add failing tests for storing run/result history in isolated SQLite.
- [ ] Implement `BenchmarkStore`.
- [ ] Wire runner to persist both files and SQLite records.
- [ ] Verify benchmark tests pass.

### Task 2: Comparison And Error Analysis

**Files:**
- Create: `evaluation/metrics/error_analysis.py`
- Create: `evaluation/metrics/run_comparison.py`
- Modify: `evaluation/metrics/metrics.py`
- Modify: `evaluation/reports/report_generator.py`
- Test: `apps/api/test_benchmark_evaluation.py`

**Interfaces:**
- Produces: `analyze_errors(results)`, `compare_run_reports(base, candidate)`.

- [ ] Add failing tests for weighted F1, grouped errors and run comparison.
- [ ] Implement metrics additions.
- [ ] Include analysis in report payload.
- [ ] Verify benchmark tests pass.

### Task 3: Benchmark API And Dashboard

**Files:**
- Modify: `apps/api/app/routes/benchmark.py`
- Modify: `apps/web/src/lib/api.ts`
- Modify: `apps/web/src/pages/Benchmark.tsx`
- Test: `apps/api/test_benchmark_evaluation.py`

**Interfaces:**
- Produces API endpoints `/api/benchmark/runs`, `/api/benchmark/runs/{run_id}`, `/api/benchmark/runs/compare`.

- [ ] Add failing API tests for list/detail/compare.
- [ ] Implement routes from `BenchmarkStore`.
- [ ] Add dashboard run selector, filters, error analysis and comparison summary.
- [ ] Verify API tests and frontend build.

### Task 4: Scientific Documentation And Review Pipeline

**Files:**
- Create/update docs in `evaluation/docs/`
- Create: `docs/articles/README.md`
- Create: `.github/workflows/benchmark.yml`
- Modify: `HANDOFF.md`

**Interfaces:**
- Produces reproducibility, annotation protocol, limitations, execution report and review checklist.

- [ ] Add documentation artifacts without claiming unvalidated science.
- [ ] Add CI workflow for API tests, benchmark contract and web build.
- [ ] Execute benchmark and verification.
- [ ] Run independent multiagent review and apply required corrections.
