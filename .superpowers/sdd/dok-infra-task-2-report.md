# Task 2 Report: SQLite Foreign Keys and Interaction Linking

## Scope

Implemented Task 2 in:

- `apps/api/app/services/learning_store.py`
- `apps/api/test_learning_store.py`

The required report is intentionally not included in the Task 2 commit.

## TDD Evidence

### RED

Added the required integration tests for:

- rejecting orphan `student_interactions` and `student_learning_profiles` records;
- allowing nullable `pipeline_metrics.interaction_id` values;
- accepting a linked interaction ID and rejecting an orphan interaction ID.

Ran:

```text
python -m pytest apps/api/test_learning_store.py -q
```

Result before implementation: `2 failed, 8 passed`.

The failures were expected:

- an orphan interaction did not raise `sqlite3.IntegrityError`;
- `save_pipeline_metrics()` did not accept `interaction_id`.

### GREEN

Implemented:

- `PRAGMA foreign_keys = ON` in `_connect()`;
- fresh-schema foreign keys from interactions and learning profiles to `students(profile_id)`;
- `profile_id` as the fresh `students` primary key;
- nullable `pipeline_metrics.interaction_id` referencing `student_interactions(interaction_id)`;
- optional `interaction_id` on `save_pipeline_metrics`, including upsert updates;
- idempotent legacy addition of the `pipeline_metrics.interaction_id` column when absent.

Re-ran:

```text
python -m pytest apps/api/test_learning_store.py -q
```

Result: `10 passed in 1.26s`.

Additional migration check created a legacy `pipeline_metrics` table, ran initialization twice, and verified that `interaction_id` was present. Result: `legacy migration is idempotent`.

## Self-Review

- Confirmed all connections created by `_connect()` enable SQLite foreign keys.
- Confirmed fresh databases use the requested parent key and FK definitions.
- Confirmed nullable and invalid linked pipeline metrics behavior through tests.
- Confirmed `ON CONFLICT(trace_id)` retains the existing upsert behavior while updating `interaction_id`.
- Ran `git diff --check`; no whitespace errors.

## Commit Scope

The commit stages only the two Task 2 source/test files. Existing unrelated `.superpowers/sdd` files remain untracked and untouched.
