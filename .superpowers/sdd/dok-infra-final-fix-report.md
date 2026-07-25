# DOK Infrastructure Final Fix Report

## Files Changed

- `apps/api/app/services/learning_store.py`
- `apps/api/app/services/dok_service.py`
- `apps/api/app/routes/chat.py`
- `apps/api/test_learning_store.py`
- `apps/api/test_dok_service.py`
- `apps/api/test_chat_learning_pipeline.py`
- `docs/architecture/dok_learning_pipeline.md`
- `.superpowers/sdd/dok-infra-final-fix-report.md`

## Fixes

- Added transactional legacy SQLite schema rebuilding during store initialization.
  Valid parent-linked interactions, profiles, and metrics are retained; orphan
  child rows are excluded, and valid metric interaction links are retained.
- Restricted fallback DOK 1 to anchored direct-recall forms without indicators
  of explanation, comparison, evidence, justification, or other mixed work.
- Replaced the chat route's default 100-row profile computation with
  `rebuild_learning_profile()`, which reads the complete history.
- Corrected the architecture documentation to describe `students.profile_id`
  as the fresh-schema primary key.

## Tests

```text
python -m pytest apps/api/test_dok_service.py apps/api/test_learning_store.py apps/api/test_cognitive_progression_service.py apps/api/test_chat_learning_pipeline.py apps/api/test_student_login_persistence.py apps/api/test_chat_persistence.py apps/api/test_analytics_categorization.py apps/api/test_llm_groq_retry.py -q
61 passed, 5 warnings in 17.86s

python -m pytest apps/api/test_learning_store.py::test_init_learning_store_migrates_legacy_schema_to_foreign_keys -q
1 passed in 0.08s

python -m compileall -q apps/api/app/services/learning_store.py apps/api/app/services/dok_service.py apps/api/app/routes/chat.py
exit 0

git diff --check -- <changed files>
exit 0; only CRLF conversion warnings were emitted
```

## Self-Review

- `init_learning_store()` rebuilds old tables only when the constrained schema
  is absent, and the migration test initializes the migrated database twice.
- Regression coverage verifies `PRAGMA foreign_key_list`, `PRAGMA
  foreign_keys`, preservation of valid rows, and rejection of orphan writes.
- DOK regressions cover all three reported mixed-task prompts while existing
  direct-recall and extended-investigation tests remain green.
- A live chat regression proves the persisted profile includes 106 interactions,
  exceeding the former default 100-row window.

## Second Fix: Conservative Recall-Only Fallback

### Files Changed

- `apps/api/app/services/dok_service.py`
- `apps/api/test_dok_service.py`
- `.superpowers/sdd/dok-infra-final-fix-report.md`

### Fix

- Replaced the permissive DOK 1 `startswith()` fallback with a recall-only
  check that requires a non-empty, single-subject request and rejects compound
  clauses, generic subjects, and proof, demonstration, derivation,
  justification, procedure, evidence, comparison, planning, or investigation
  indicators.
- Added regressions for listing with demonstration, definition with proof, and
  identification with a step-by-step derivation. Each now returns heuristic
  DOK 2 with confidence at or below 0.5.

### Tests

```text
python -m pytest apps/api/test_dok_service.py -q
19 passed in 0.13s

python -m pytest apps/api/test_dok_service.py apps/api/test_learning_store.py apps/api/test_cognitive_progression_service.py apps/api/test_chat_learning_pipeline.py apps/api/test_student_login_persistence.py apps/api/test_chat_persistence.py apps/api/test_analytics_categorization.py apps/api/test_llm_groq_retry.py -q
64 passed, 5 warnings in 18.56s
```

### Self-Review

- Clear direct-recall prompts and explicit extended-investigation prompts remain
  covered by their existing tests.
- The fallback stays bounded: any uncertain or mixed request reaches the DOK 2,
  confidence 0.35 heuristic default rather than attempting a higher inference.
- The focused suite passed; its five warnings are pre-existing deprecations from
  SWIG types and FastAPI `on_event` usage.
