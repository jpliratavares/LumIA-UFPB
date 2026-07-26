# Task 1 Report: Data Integrity Schema V3

## RED

Command:

```powershell
python -m pytest apps/api/test_learning_store.py -q
```

Output:

```text
..............FFF                                                        [100%]
================================== FAILURES ===================================
test_learning_store_schema_v3_constraints_indexes_and_pragmas
AssertionError: required V3 student_interactions columns were absent.

test_learning_store_rejects_invalid_dok_confidence_type_and_status_direct_sql
sqlite3.OperationalError: table student_interactions has no column named dok_source

test_learning_store_rejects_profile_user_mismatch_when_student_id_is_present
Failed: DID NOT RAISE <class 'sqlite3.IntegrityError'>

3 failed, 14 passed in 2.82s
```

The failures demonstrated the missing V3 columns and the lack of profile/student identity enforcement.

## Implementation Summary

- Added SQLite busy timeout and WAL journal-mode setup to every learning-store connection.
- Rebuilt the current schema contract with V3 traceability, interaction-semantic, profile-cache, and pipeline-metadata columns.
- Added the required SQLite CHECK constraints, V3 interaction indexes, direct profile foreign keys, and composite `(profile_id, student_id)` foreign keys.
- Updated schema detection and the forward migration. Valid legacy rows are copied; historical interactions receive explicit legacy DOK provenance and ineligible legacy interaction semantics; inconsistent or invalid legacy rows are excluded; migration finishes with `PRAGMA foreign_key_check`.
- Preserved existing helper signatures for current callers. New optional metadata arguments use conservative legacy defaults until later DOK and interaction-semantics tasks provide authoritative values.

## GREEN

Required command:

```powershell
python -m pytest apps/api/test_learning_store.py -q
```

Output:

```text
.................                                                        [100%]
17 passed in 5.59s
```

Compatibility command:

```powershell
python -m pytest apps/api/test_chat_learning_pipeline.py -q
```

Output:

```text
.....                                                                    [100%]
5 passed, 5 warnings in 26.45s
```

The warnings are existing FastAPI lifecycle and SWIG deprecation warnings; no test failures occurred.

## Changed Files

- `apps/api/app/services/learning_store.py`
- `apps/api/test_learning_store.py`
- `.superpowers/sdd/arch-consolidation-task-1-report.md` (this report; intentionally not included in the implementation commit)

## Self-Review

- Confirmed all V3 columns, required indexes, pragmas, direct-SQL constraints, and profile/student mismatch checks are covered by tests.
- Confirmed all child rows retaining a student identifier enforce the profile/student pair when both fields are present, while pipeline metrics remain nullable before profile resolution.
- Confirmed legacy provenance values exactly use `legacy`, `legacy_unknown`, NULL prompt/model fields, and `legacy DOK provenance unavailable`.
- Confirmed the migration runs `foreign_key_check` after removing legacy tables so invalid historical records do not produce false violations after V3 rebuild.
- Confirmed chat learning persistence remains compatible without wiring Task 3 DOK classification or Task 4 interaction semantics behavior.

## Concerns

None for Task 1. The chat-learning compatibility suite emits pre-existing deprecation warnings that are outside this task's allowed files and scope.

## Review Fix: Complete Index Contract and WAL Backups

### RED

Command:

```powershell
.\\.venv\\Scripts\\python.exe -m pytest apps/api/test_learning_store.py -k schema_v3_constraints_indexes_and_pragmas -q
```

Output:

```text
FAILED apps/api/test_learning_store.py::test_learning_store_schema_v3_constraints_indexes_and_pragmas
AssertionError: ('profile_id', 'interaction_type', 'timestamp') !=
('profile_id', 'interaction_type', 'timestamp', 'id')
1 failed, 16 deselected
```

Migration regression RED output after replacing the named pipeline index with
the wrong column order:

```text
AssertionError: () != ('profile_id', 'created_at')
1 failed, 16 deselected
```

### GREEN

Command:

```powershell
.\\.venv\\Scripts\\python.exe -m pytest apps/api/test_learning_store.py -k schema_v3_constraints_indexes_and_pragmas -q
```

Output:

```text
1 passed, 16 deselected
```

Final verification:

```powershell
.\\.venv\\Scripts\\python.exe -m pytest apps/api/test_learning_store.py -q
.\\.venv\\Scripts\\python.exe -m pytest apps/api/test_chat_learning_pipeline.py -q
```

```text
17 passed in 5.22s
5 passed, 5 warnings in 29.82s
```

### Changed Files

- `apps/api/app/services/learning_store.py`
- `apps/api/test_learning_store.py`
- `docs/architecture/dok_learning_pipeline.md`
- `.superpowers/sdd/arch-consolidation-task-1-report.md`

## Re-review Fix: Repair V3 Indexes Without Remigration

### RED

Added a regression that creates a V3 interaction with non-legacy DOK provenance,
academic interaction semantics, and learning-profile cache metadata, removes a
required index, and re-initializes the store. Before the fix it failed because
the migration replaced those values with legacy defaults:

```text
1 failed, 1 passed, 17 deselected
```

Added a WAL regression that records statements issued by `_connect()`. With the
existing WAL statement temporarily removed, it failed because no
`PRAGMA journal_mode = WAL` statement was observed.

### GREEN

- Split structural V3 detection from index completeness. Structurally current
  schemas with missing or incorrectly defined named indexes now repair those
  indexes in place; only structurally legacy schemas are rebuilt and migrated.
- Kept `PRAGMA journal_mode = WAL` in `_connect()` and added direct coverage
  that the statement is attempted while accepting SQLite fallback journal modes.

Verification:

```powershell
.\.venv\Scripts\python.exe -m pytest apps/api/test_learning_store.py -q
.\.venv\Scripts\python.exe -m pytest apps/api/test_chat_learning_pipeline.py -q
```

```text
19 passed in 5.64s
5 passed, 5 warnings in 14.54s
```
