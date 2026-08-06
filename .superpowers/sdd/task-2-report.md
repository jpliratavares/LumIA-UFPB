# Task 2 Report: Teacher Scope Uses Canonical Subjects

## Status

DONE

## Implementation

- Added `_list_subjects_from_enrolled_json` as the second teacher-subject source, after `professor_subjects.json` and before directory fallback.
- Added `get_professor_subject_refs(user_id)` while preserving `get_professor_subjects` and `is_professor_of`.
- Updated `is_professor_of` to compare subjects through `same_subject`.
- Canonical refs are deduplicated with `dedupe_subjects` and expose raw subject, canonical key, display name, SIGAA code, and class section.
- No production hardcoding of teacher, student, or discipline names was added.

## TDD Evidence

1. Added `apps/api/test_professor_subject_scope.py` before production changes.
2. RED command: `python -m pytest apps/api/test_professor_subject_scope.py -q`
   - Result: `2 failed`.
   - Failures were the missing `get_professor_subject_refs` function and non-canonical comparison rejecting a SIGAA-form subject.
3. Implemented the minimal production changes in `apps/api/app/services/professor_service.py`.
4. GREEN command: `python -m pytest apps/api/test_subject_resolver.py apps/api/test_professor_subject_scope.py apps/api/test_security_permissions.py -q`
   - Result: `13 passed, 5 warnings in 21.78s`.

## Commit

- `6e90187 feat: resolve teacher subject scope canonically`
- Commit contains only `apps/api/app/services/professor_service.py` and `apps/api/test_professor_subject_scope.py`.

## Verification

- `git diff --check` passed.
- Existing unrelated worktree changes in `.superpowers/sdd/*` and `token_limits.json` were not staged.

## Concerns

Only pre-existing deprecation warnings from FastAPI and imported native modules were reported by pytest.
