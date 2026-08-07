# Branch Audit - Benchmark DOK Scientific Infrastructure

Date: 2026-08-07

## Scope

This audit covers the current LumIA branch before further implementation of the
DOK benchmark laboratory. It reviewed architecture, documentation, analytics,
pipeline, classifier, persistence, tests, frontend and backend.

## Existing Architecture

LumIA already has a production DOK classification path:

- `apps/api/app/services/dok_service.py` exposes `classify_dok`.
- `apps/api/app/prompts/dok.py` defines `DOK_PROMPT_VERSION = "dok_prompt_v1"`.
- `DOK_METHODOLOGY_VERSION = "webb_dok_cognitive_load_v1"`.
- `apps/api/app/services/question_analysis_service.py` calls the classifier.
- `apps/api/app/services/chat_pipeline.py` uses the analysis pipeline during chat.
- `apps/api/app/services/learning_store.py` persists student-facing learning data.
- `apps/api/app/services/learning_analytics_service.py` builds pedagogical analytics
  from `student_interactions`.

The benchmark work currently in the branch introduces:

- `evaluation/benchmark/loader.py`
- `evaluation/benchmark/dataset/*`
- `evaluation/benchmark/schemas/*`
- `evaluation/runner/benchmark_runner.py`
- `evaluation/metrics/metrics.py`
- `evaluation/metrics/confusion_matrix.py`
- `evaluation/reports/report_generator.py`
- `apps/api/app/routes/benchmark.py`
- `apps/web/src/pages/Benchmark.tsx`
- `apps/api/test_benchmark_evaluation.py`

These files are currently untracked or modified in the working tree.

## What Already Exists

### Dataset

The benchmark dataset is versioned as `benchmark_dok_v1` and split into:

- `dok1`
- `dok2`
- `dok3`
- `dok4`
- `ambiguous`
- `compound`
- `insufficient_context`
- `adversarial`

The current seed dataset has 8 cases. These cases are enough to exercise the
pipeline but are not a scientifically validated gold standard.

### Runner

`BenchmarkRunner` loads the dataset, calls the same production classifier
function (`classify_dok`), compares expected and predicted DOK, computes metrics
and writes file-based reports under `evaluation/reports`.

### Reports

The current runner writes:

- `benchmark_report.json`
- `benchmark_report.md`
- `metrics.json`
- `evaluation/reports/latest.json`

The latest stored run has:

- total cases: 8
- classifiable cases: 6
- accuracy: 0.3333
- macro F1: 0.25
- coverage: 1.0

### Dashboard

The React dashboard at `/benchmark` shows:

- accuracy
- macro F1
- coverage
- divergence counts
- performance by DOK
- confidence calibration
- confusion matrix
- run version metadata
- incorrect cases
- inconclusive cases

Benchmark routes are exposed as:

- `GET /api/benchmark/runs/latest`
- `GET /api/benchmark/reports/latest`

Per the user's explicit instruction, benchmark routes are currently not protected
by RBAC.

### Tests

Current benchmark tests cover:

- dataset loading
- metric calculation
- runner execution with a fake classifier
- report persistence
- latest report API route

Existing DOK tests cover prompt and classifier fallback behavior.

## What Is Missing

### Scientific Dataset Process

The requested "office of agents" is not yet persisted as artifacts. Missing:

- literature curator output
- dataset design brief
- independent question generator outputs
- blind annotator outputs
- consensus builder output
- dataset auditor output
- benchmark validator output

No generated synthetic cases should be presented as literature-derived or human
validated. Synthetic infrastructure cases must be explicitly marked.

### Literature And Annotation Protocol

The repository references DOK/Webb methodology but does not yet contain a
complete literature review or operational annotation protocol. Missing:

- DOK rubric with observable criteria
- source/page traceability
- human annotation protocol
- consensus/adjudication rules
- inter-annotator agreement plan
- limitations of synthetic cases

### Persistence

Benchmark persistence is currently file-based. Missing a proper queryable
history:

- `BenchmarkRun` storage
- `BenchmarkResult` storage
- run listing by version/model/prompt/methodology
- run comparison
- dataset hash / case set hash
- git commit / config hash
- atomic latest pointer

Benchmark data must remain separate from `student_interactions` to avoid
contaminating student analytics and cognitive profiles.

### Metrics

Current metrics include accuracy, macro F1, per-DOK precision/recall/F1,
coverage, confusion matrix and confidence buckets. Missing:

- weighted F1
- normalized confusion matrix
- error grouping by discipline, DOK, topic, verb and context
- low-confidence analysis
- context-insufficient analysis
- trend/comparison between runs

### Dashboard

Current dashboard only shows the latest run. Missing:

- list of historical runs
- run detail by ID
- side-by-side run comparison
- filters by category, DOK, status, confidence, topic and comparison type
- dataset distribution view
- expected rationale vs produced rationale side-by-side
- error analysis panels

### Test And Review Pipeline

There is no GitHub Actions workflow in `.github/workflows`. Missing:

- API unit test job
- benchmark contract job
- frontend lint/build job
- optional/manual benchmark execution job
- explicit exclusion of live/slow tests from PR gate

## Architectural Risks

- `classify_dok` falls back silently to heuristic behavior. This is acceptable
  for product resilience but risky for scientific benchmarking unless the source
  is clearly recorded and analyzed.
- The fallback never predicts DOK 3 or DOK 4, which explains poor DOK 3/4
  benchmark performance when no LLM key is available.
- The current dataset is too small for scientific claims.
- Existing documentation has some tension around fallback behavior; the current
  implementation returns only DOK 1 or DOK 2 in fallback.
- File-based `latest.json` is simple but fragile for long-term comparison.
- Benchmark reports are public through the API by current design, following the
  user's latest request to remove RBAC.

## Recommended Implementation Slices

1. Add durable benchmark storage with `benchmark_runs` and `benchmark_results`
   in an evaluation-specific SQLite database or isolated tables.
2. Add run listing, run detail and run comparison APIs.
3. Extend metrics with weighted F1, normalized matrix and error analysis.
4. Expand dashboard with run history, filters and comparison views.
5. Add scientific documentation: literature review, annotation protocol,
   limitations and reproducibility guide.
6. Persist office-of-agents outputs as auditable artifacts.
7. Add CI/review pipeline and stricter benchmark tests.

## Completion Status Against Mission

- Benchmark implemented: partial
- Dataset implemented: partial seed dataset only
- Runner implemented: partial
- Persistence implemented: partial file-based only
- Dashboard implemented: partial latest-run view only
- Benchmark executed: yes, seed run exists
- Metrics generated: partial
- Reports generated: partial
- Documentation complete: no
- Tests executed: partial in prior turn; pipeline incomplete
- Scientific review performed: audit only, not final validation
- Final committee approved: no

