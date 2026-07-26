# Task 5 Report: Profile Rebuild from Academic Profile Evidence

## Status

Complete.

## Commit

- `4952bd1` - `feat: rebuild profiles from academic profile evidence`

## Changed Files

- `apps/api/app/services/learning_store.py`
- `apps/api/app/services/cognitive_progression_service.py`
- `apps/api/test_learning_store.py`
- `apps/api/test_cognitive_progression_service.py`

## RED

Command:

```bash
python -m pytest apps/api/test_learning_store.py::test_profile_rebuild_uses_only_learning_eligible_academic_interactions -q
```

Result:

- Failed as expected.
- Failure reason: `AttributeError`, `learning_store.rebuild_learning_profile_by_profile_id` did not exist.

Command:

```bash
python -m pytest apps/api/test_learning_store.py::test_profile_rebuild_uses_only_learning_eligible_academic_interactions apps/api/test_learning_store.py::test_list_academic_interactions_by_profile_id_filters_and_orders_evidence apps/api/test_learning_store.py::test_profile_rebuild_persists_stable_source_interaction_hash -q
```

Result:

- Failed as expected.
- Failure reasons: missing `rebuild_learning_profile_by_profile_id` and `list_academic_interactions_by_profile_id`.

Command:

```bash
python -m pytest apps/api/test_cognitive_progression_service.py::test_analyzer_is_deterministic_for_same_input_rows -q
```

Result:

- Failed as expected.
- Failure reason: repeated calls differed only by `analyzed_at`, which was derived from `time.time()`.

## GREEN

Command:

```bash
python -m pytest apps/api/test_learning_store.py::test_profile_rebuild_uses_only_learning_eligible_academic_interactions apps/api/test_learning_store.py::test_list_academic_interactions_by_profile_id_filters_and_orders_evidence apps/api/test_learning_store.py::test_profile_rebuild_persists_stable_source_interaction_hash apps/api/test_cognitive_progression_service.py::test_analyzer_is_deterministic_for_same_input_rows -q
```

Result:

- `4 passed in 0.51s`

Command:

```bash
python -m pytest apps/api/test_learning_store.py apps/api/test_cognitive_progression_service.py -q
```

Result:

- `40 passed in 5.49s`

Command:

```bash
git diff --check -- apps/api/app/services/learning_store.py apps/api/app/services/cognitive_progression_service.py apps/api/test_learning_store.py apps/api/test_cognitive_progression_service.py
```

Result:

- No whitespace errors.
- Git emitted Windows line-ending warnings for the four touched files.

## Implementation Summary

- Added `list_academic_interactions_by_profile_id(profile_id, limit=None)`.
- Added `rebuild_learning_profile_by_profile_id(profile_id, model, lumia_version)`.
- Kept `rebuild_learning_profile(student_id, ...)` as a compatibility wrapper.
- Rebuild now uses only persisted interactions with `interaction_type = 'academic'` and `learning_eligible = 1`.
- Rebuild persists `source_interaction_count`.
- Rebuild persists `source_interaction_hash` as a SHA-256 hash over stable ordered `interaction_id`, `dok_level`, `dok_confidence`, `dok_source`, and `timestamp`.
- Cognitive progression analysis no longer reads wall-clock time; `analyzed_at` is derived deterministically from input row timestamps, or `0.0` when no timestamps are present.

## Self-Review

- Scope stayed limited to the four requested tracked code/test files.
- No schema changes were made.
- Public wrapper behavior for student-id rebuild is preserved.
- The new helper filters by profile id, academic type, and learning eligibility in SQL instead of relying on post-query filtering.
- Source hash uses the same ordered rows that feed the profile analyzer.
- Analyzer remains local and deterministic; it does not read memory or external services.

## Concerns

- `analyzed_at` is now a deterministic evidence timestamp rather than wall-clock execution time. This matches the Task 5 determinism requirement, but callers that interpreted it as execution time should use profile `computed_at` instead.
- Git reported CRLF conversion warnings on Windows; no whitespace errors were detected.

