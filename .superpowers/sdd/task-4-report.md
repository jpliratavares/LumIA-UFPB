# Task 4 Report: Analytics Evidence Queries and Hashing

## Status

DONE

## Scope

Implemented only the Task 4 analytics evidence query and evidence hashing helpers in `apps/api/app/services/learning_store.py`, with focused coverage in `apps/api/test_learning_analytics_evidence.py`.

## Changes

- Added `list_academic_interactions_for_profiles(profile_ids, limit=None)`.
  - Returns an empty list for no profile IDs.
  - Queries persisted `student_interactions` rows only.
  - Includes only `interaction_type = 'academic'` and `learning_eligible = 1` rows.
  - Orders evidence by `timestamp ASC, id ASC`.
  - Supports an optional non-negative limit.
- Added `build_interaction_evidence_hash(interactions)`.
  - Selects the evidence fields required by the brief.
  - Sorts deterministically by timestamp and interaction ID.
  - Serializes with stable compact JSON and hashes with SHA-256.
- Added tests proving operational interactions are excluded and DOK changes alter the evidence hash.

## TDD Evidence

The new tests were run before production changes and failed as expected because both helpers were missing:

```text
2 failed in 0.55s
AttributeError: module 'app.services.learning_store' has no attribute 'list_academic_interactions_for_profiles'
AttributeError: module 'app.services.learning_store' has no attribute 'build_interaction_evidence_hash'
```

After the minimal implementation, the focused tests passed:

```text
python -m pytest apps/api/test_learning_analytics_evidence.py apps/api/test_learning_store.py -q
32 passed in 8.33s
```

## Verification

The full API test suite passed:

```text
python -m pytest apps/api -q
148 passed, 1 skipped, 65 warnings in 61.69s
```

Warnings are existing dependency/application deprecations and did not cause failures.

## Git Hygiene

Only these Task 4 files were staged and committed:

- `apps/api/app/services/learning_store.py`
- `apps/api/test_learning_analytics_evidence.py`

The existing changes to `token_limits.json` and `.superpowers/sdd` files were not staged.

## Commit

Commit message: `feat: expose persisted analytics evidence queries`

