# Task 7 Report: Learning Recording and Observability

## Status

Complete.

## Commit

- `42fa087` - `feat: record learning and observability outcomes`

## Changed Files

- `apps/api/app/services/learning_recording_service.py`
- `apps/api/app/services/pipeline_observer.py`
- `apps/api/app/routes/chat.py`
- `apps/api/test_learning_recording_service.py`
- `apps/api/test_pipeline_observer.py`
- `apps/api/test_chat_learning_pipeline.py`

`apps/api/app/services/learning_store.py` was inspected but did not require changes.

## TDD Evidence

### RED 1

Command:

```bash
python -m pytest apps/api/test_learning_recording_service.py apps/api/test_pipeline_observer.py -q
```

Result: failed during collection because `app.services.learning_recording_service` and `app.services.pipeline_observer` did not exist.

### GREEN 1

Command:

```bash
python -m pytest apps/api/test_learning_recording_service.py apps/api/test_pipeline_observer.py -q
```

Result: `2 passed in 0.30s`.

### RED 2

Command:

```bash
python -m pytest apps/api/test_chat_learning_pipeline.py::test_chat_message_persists_dok_interaction_profile_and_metrics -q
```

Result: failed with `KeyError: 'dok_classification'` because route metrics still saved empty `stage_statuses_json`.

### GREEN 2

Command:

```bash
python -m pytest apps/api/test_chat_learning_pipeline.py::test_chat_message_persists_dok_interaction_profile_and_metrics -q
```

Result: `1 passed`.

### RED 3

Command:

```bash
python -m pytest apps/api/test_learning_recording_service.py::test_learning_recording_reports_profile_error_when_rebuild_fails -q
```

Result: failed with `RuntimeError: profile rebuild failed`, proving rebuild errors were not represented by the service result.

### GREEN 3

Command:

```bash
python -m pytest apps/api/test_learning_recording_service.py::test_learning_recording_reports_profile_error_when_rebuild_fails -q
```

Result: `1 passed in 0.15s`.

### Required Final GREEN

Command:

```bash
python -m pytest apps/api/test_learning_recording_service.py apps/api/test_pipeline_observer.py apps/api/test_chat_learning_pipeline.py -q
```

Result: `11 passed, 5 warnings in 14.11s`.

Warnings were existing deprecation warnings from FastAPI `on_event` and Python import/SWIG types.

### Diff Check

Command:

```bash
git diff --check -- apps/api/app/services/learning_recording_service.py apps/api/app/services/pipeline_observer.py apps/api/app/routes/chat.py apps/api/test_learning_recording_service.py apps/api/test_pipeline_observer.py apps/api/test_chat_learning_pipeline.py
```

Result: exit code 0. Git printed CRLF conversion warnings for touched files, but no whitespace errors.

## Implementation Summary

- Added `LearningRecordResult` and `record_learning_interaction`.
- The recording service resolves the student by `profile_id`, persists DOK provenance and interaction semantics through `save_student_interaction`, rebuilds learning profiles only when `learning_eligible`, and reports profile rebuild as `rebuilt`, `skipped`, or `error`.
- Added `save_pipeline_observation` as the dedicated wrapper for `save_pipeline_metrics`.
- Updated `chat.py` to route successful, Groq-error, persistence-error, and RAG retrieval-error metrics through `save_pipeline_observation`.
- Updated `chat.py` to persist `stage_statuses`, `classifier_metadata`, and `analysis_metadata` from `QuestionAnalysis` and `LearningRecordResult`.
- Replaced the inline `save_student_interaction` plus `rebuild_learning_profile` flow in `chat.py` with `record_learning_interaction`.
- Preserved `MessageResponse`, token increment timing, quick/RAG branching, `save_question` eligibility behavior, and HTTP error semantics.

## Self-Review

- Staging was limited to intended code/test files. `token_limits.json` and existing `.superpowers` files were not staged.
- `learning_store.py` already exposed the required metadata fields and helper functions, so no store changes were made.
- Persistence failures in the route still result in a 200 response with `pipeline_metrics.status = 'persistence_error'`, matching prior public behavior.
- RAG retrieval failures still return HTTP 500 and now include analysis stage/classifier metadata when metrics can be saved.
- Groq error responses still return the existing `MessageResponse` shape and skip learning interaction persistence.

## Concerns

- The required suite passes, but the broader repository test suite was not run.
- Existing warnings remain: FastAPI `on_event` deprecation and Python import/SWIG deprecation warnings.

## Follow-Up Fix: Profile Rebuild Failure Metrics

### Changed Files

- `apps/api/app/routes/chat.py`
- `apps/api/test_chat_learning_pipeline.py`

### RED

Command:

```bash
python -m pytest apps/api/test_chat_learning_pipeline.py::test_chat_message_marks_metrics_when_profile_rebuild_fails -q
```

Result: failed as expected because `pipeline_metrics.status` was `success` when `analysis_metadata_json.profile_status` was `error`.

### GREEN

Command:

```bash
python -m pytest apps/api/test_chat_learning_pipeline.py::test_chat_message_marks_metrics_when_profile_rebuild_fails -q
```

Result: `1 passed, 5 warnings in 12.10s`.

### Required Covering Suite

Command:

```bash
python -m pytest apps/api/test_learning_recording_service.py apps/api/test_pipeline_observer.py apps/api/test_chat_learning_pipeline.py -q
```

Result: `12 passed, 5 warnings in 12.81s`.

### Commit

- `7aecfdca11530e3ffbb83775925babdb91859640` - `fix: mark profile rebuild failures in metrics`

### Self-Review

- The route-level regression uses the real learning recording service and forces only the profile rebuild to fail, so the interaction still persists and produces a real `interaction_id`.
- Public `MessageResponse` behavior remains a 200 response with the same answer/model metadata.
- `profile_status="skipped"` remains success because the route only promotes `profile_status="error"` to `persistence_error`.
- Staging was limited to `apps/api/app/routes/chat.py` and `apps/api/test_chat_learning_pipeline.py`; `token_limits.json` and `.superpowers` files were not staged.
