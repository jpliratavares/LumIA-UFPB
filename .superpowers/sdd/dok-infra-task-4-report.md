# Task 4 Report: Learning Profile as Derived Cache

## Status

Implemented `rebuild_learning_profile(student_id, model, lumia_version)` in
`apps/api/app/services/learning_store.py`.

The helper returns `None` when the student does not exist. For an existing
student, it reads stored interactions, derives the cognitive profile and DOK
distribution, persists the `student_learning_profiles` cache, and returns the
saved row. Cognitive progression imports are local to the helper to avoid a
circular dependency.

## Tests

Added the required rebuild-cache integration test to
`apps/api/test_learning_store.py`.

RED verification:

```text
AttributeError: module 'app.services.learning_store' has no attribute
'rebuild_learning_profile'
```

GREEN verification:

```text
python -m pytest apps/api/test_learning_store.py apps/api/test_cognitive_progression_service.py -q
23 passed in 1.20s
```

## Concerns

None.

## Review Fixes

### Changed Files

- `apps/api/app/services/learning_store.py`
- `apps/api/test_learning_store.py`
- `.superpowers/sdd/dok-infra-task-4-report.md`

### Fix

`rebuild_learning_profile()` now reads the complete `student_interactions`
history by requesting an unbounded interaction list. The public default remains
the existing 100-row most-recent window for callers that do not request the
unbounded read.

Added regression coverage that confirms rebuilding from 105 interactions
persists a distribution totaling 105, plus coverage that rebuilding an unknown
student returns `None`.

### Test Command and Output

```text
python -m pytest apps/api/test_learning_store.py apps/api/test_cognitive_progression_service.py -q
25 passed in 2.01s
```

### Self-Review

Confirmed the profile remains a derived cache: rebuilding only reads
`student_interactions`, derives cognitive data, and writes the profile cache.
The existing default interaction-list behavior remains unchanged for unrelated
callers.
