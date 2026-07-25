# Task 4 Report: SIGAA Student Creation

## Summary

SIGAA login now initializes the learning store, upserts the authenticated student after
the final enrolled-course list is resolved, and returns the stable student `profile_id`.
Application startup initializes the learning store schema. `LoginResponse` exposes an
optional `profile_id`.

## TDD Evidence

1. Added `apps/api/test_student_login_persistence.py` before production changes.
2. RED command: `python -m pytest apps/api/test_student_login_persistence.py -q`
   - Result: failed as expected with `KeyError: 'profile_id'`.
3. Implemented the minimal login, schema, and startup integration.
4. GREEN command: `python -m pytest apps/api/test_student_login_persistence.py -q`
   - Result: `1 passed`.

## Test Commands And Results

- `python -m pytest apps/api/test_student_login_persistence.py -q`: passed, 1 test.
- `python -m pytest apps/api/test_sigaa_sync_service.py::test_sigaa_login_passes_password_only_in_environment -q`: passed, 1 test.
- `python -m pytest apps/api/test_learning_store.py -q`: passed, 7 tests.
- `python -m pytest apps/api/test_sigaa_sync_service.py -q`: 3 passed, 3 failed.
  The failures are pre-existing expectations that course names and course folders retain
  spaces. Existing `ensure_login_subject_dirs()` normalizes them with underscores and
  then returns the normalized enrolled list. Task 4 intentionally preserves that behavior.

## Files Changed

- `apps/api/app/main.py`
- `apps/api/app/schemas.py`
- `apps/api/app/services/sigaa_login_service.py`
- `apps/api/test_student_login_persistence.py`
- `apps/api/test_sigaa_sync_service.py`

## Self-Review

- Student creation happens after `_enrolled.json` is read, so stored subjects match the
  final response subjects and existing course normalization behavior is unchanged.
- The persisted profile ID comes from `upsert_student`, preserving the ID on repeat logins.
- The service initializes the store defensively for direct service callers that bypass
  FastAPI startup, while startup still initializes the schema as required.
- No changes were made to `.env.example` or `token_limits.json`.
- This report is not included in the Task 4 commit.
