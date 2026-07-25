# Task 1 Report: SQLite Learning Store

## TDD Evidence

- Read the source-of-truth brief at `.superpowers/sdd/task-1-brief.md` and the persistence design.
- Added the brief's schema and stable-profile-id tests before production code.
- RED command: `python -m pytest apps/api/test_learning_store.py -q`
- RED result: collection failed with `ImportError: cannot import name 'learning_store' from 'app.services'`, confirming the requested module was absent.
- Implemented the SQLite store and configuration constants.
- Added coverage for interactions, ordering, confidence clamping, invalid DOK levels, profile JSON, and metrics JSON.

## Test Commands and Results

- `python -m pytest apps/api/test_learning_store.py -q` -> `5 passed`
- `python -m compileall -q apps/api/app apps/api/test_learning_store.py` -> passed with exit code 0
- `git diff --check` -> passed with no whitespace errors

## Files Changed

- `apps/api/app/config.py`: added `LEARNING_DB_PATH` and `LUMIA_VERSION`.
- `apps/api/app/services/learning_store.py`: added SQLite schema initialization and student, interaction, profile, and pipeline metric persistence helpers.
- `apps/api/test_learning_store.py`: added five focused persistence tests.

## Implementation Notes

- Schema creation is idempotent and uses the four required tables.
- Student `profile_id` values are UUIDs generated once and reused on upsert.
- JSON values use `ensure_ascii=False`.
- DOK levels are restricted to 1 through 4 and confidence is clamped to 0.0 through 1.0.
- Interactions are returned in ascending timestamp order.
- Profile and metric writes are upserts for the latest profile and unique trace ID.

## Self-Review

- Confirmed all design-document columns are represented in the schema.
- Confirmed the module uses only the requested standard-library persistence approach.
- Confirmed the timestamp path preserves an explicit `0` value.
- Confirmed no changes to `.env.example` or `token_limits.json` were staged or included.
- Broader application tests were not run because this task's brief specifies the focused learning-store suite; the design document records unrelated pre-existing SIGAA failures in the full suite.

## Reviewer Fix: Strict DOK Level Type

- Added a parametrized regression test proving `dok_level=1.0` and `dok_level=True` each raise `ValueError`.
- RED command: `python -m pytest apps/api/test_learning_store.py -q`
- RED result: both new cases failed because equality-based set membership accepted those values.
- Production fix: `save_student_interaction()` now requires `type(dok_level) is int` before checking the allowed range.
- GREEN command: `python -m pytest apps/api/test_learning_store.py -q`
- GREEN result: `7 passed`.
- Fix commit: pending at report-write time.
