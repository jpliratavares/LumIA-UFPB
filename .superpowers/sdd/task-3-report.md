# Task 3 Report: Persisted Pedagogical Report Cache

## Status

DONE

## Scope Delivered

- Added `pedagogical_report_cache` to the learning-store schema, including the required single-column and composite foreign keys to `students`, uniqueness constraint, status and non-negative count checks, and both required indexes.
- Extended current-schema detection and index repair so existing learning databases migrate to the new schema while preserving the existing learning tables and user data.
- Added `save_pedagogical_report_cache` and `get_pedagogical_report_cache` with the specified evidence-hash key and `NULL`-safe period matching.
- Added global academic-interaction and student-evidence listing helpers. The existing `list_academic_interactions_by_profile_id` remains unchanged.
- Added the required cache tests for schema/FK creation, report round-trip, and orphan-profile rejection.

## TDD Evidence

1. Added `apps/api/test_pedagogical_report_cache.py` before production code.
2. Ran `python -m pytest apps/api/test_pedagogical_report_cache.py -q`.
   - Expected red result observed: 3 failures because the cache table and `save_pedagogical_report_cache` helper did not exist.
3. Implemented the minimal schema and persistence helpers in `apps/api/app/services/learning_store.py`.
4. Ran `python -m pytest apps/api/test_pedagogical_report_cache.py apps/api/test_learning_store.py apps/api/test_chat_learning_pipeline.py -q`.
   - Result: 43 passed, 5 deprecation warnings, in 22.21s.
5. Ran `git diff --check`; it completed without whitespace errors.

## Commit

- `3db6ca3 feat: persist pedagogical report cache`

## Scope Control

- The commit contains only `apps/api/app/services/learning_store.py` and `apps/api/test_pedagogical_report_cache.py`.
- `token_limits.json` and existing `.superpowers/sdd` changes were not staged.

## Concerns

None for the implemented task. The focused test run emits existing Python/FastAPI deprecation warnings.

## Review Fix: Null Period Cache Keys

### Root Cause

SQLite considers `NULL` values distinct in a composite `UNIQUE` constraint. The original cache-key constraint therefore did not conflict for two full-period cache entries where both `period_start` and `period_end` were `NULL`, so the upsert inserted duplicates and subsequent reads could return the stale row.

### TDD Evidence

1. Added `test_report_cache_upserts_full_period_entries_with_null_bounds` before changing production code.
2. Ran `python -m pytest apps/api/test_pedagogical_report_cache.py -q`.
   - Expected RED result observed: the new test failed because the second save returned the original `summary_text`, demonstrating a duplicate cache row.
3. Added partial unique indexes for all nullable-period key shapes, matching upsert conflict targets, and deduplicate affected legacy rows before index creation.
4. Re-ran the focused cache test: `4 passed in 0.40s`.
5. Ran `python -m pytest apps/api/test_pedagogical_report_cache.py apps/api/test_learning_store.py apps/api/test_chat_learning_pipeline.py -q`.
   - Result: `44 passed, 5 warnings in 32.64s`.

### Scope

- Modified only `apps/api/app/services/learning_store.py` and `apps/api/test_pedagogical_report_cache.py` for the fix.
- The report remains intentionally unstaged; `token_limits.json` and `.superpowers/sdd` files are excluded from the commit.
