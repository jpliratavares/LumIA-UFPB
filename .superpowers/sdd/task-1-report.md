# Task 1: Generic Subject Resolver

## Status

DONE_WITH_CONCERNS

## Requirements Implemented

- Added `apps/api/app/services/subject_resolver.py`.
- Added `apps/api/test_subject_resolver.py` with the five tests from the brief.
- Implemented `SubjectResolution`, `canonical_subject_key`, `resolve_subject`, `same_subject`, and `dedupe_subjects`.
- Subject handling is generic and contains no production hardcoding of teachers, students, or disciplines.

## TDD Evidence

1. Added the test before production code.
2. Ran `python -m pytest apps/api/test_subject_resolver.py -q` before implementation.
3. Expected red failure observed during collection:
   `ModuleNotFoundError: No module named 'app.services.subject_resolver'`.
4. Added the minimal implementation and reran the focused suite.
5. Final result: `5 passed in 0.08s`.

## Concern

The implementation snippet in the brief required two small corrections to satisfy its own exact assertions: SIGAA delimiter metadata must be extracted before hyphens are normalized, and the verbatim `MatemÃ¡tica` fixture requires decoding that mojibake sequence before accent stripping. These corrections are isolated to the generic resolver and preserve the specified outputs.

## Commit

`feat: add generic subject resolver`
