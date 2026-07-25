# Task 5 Report: Chat Pipeline Persistence and Metrics

## TDD Evidence

1. Added `apps/api/test_chat_learning_pipeline.py` before production changes.
2. RED: `python -m pytest apps/api/test_chat_learning_pipeline.py -q` produced 2 failures because `MessageResponse` did not include `dok_level`.
3. GREEN: added optional response metadata plus DOK classification, interaction/profile persistence, and pipeline metrics. The focused suite then passed with 2 tests.
4. Added an error-path assertion that an absent student is lazily created even when the answer model is `GROQ_ERROR`.
5. RED: the focused suite produced 1 failure because the early return did not create the student.
6. GREEN: resolved the student after answer generation before the early return. The focused suite again passed with 2 tests.

## Verification

- `python -m pytest apps/api/test_chat_learning_pipeline.py -q`: 2 passed.
- `python -m pytest apps/api/test_chat_persistence.py apps/api/test_learning_store.py apps/api/test_dok_service.py apps/api/test_cognitive_progression_service.py apps/api/test_chat_learning_pipeline.py -q`: 28 passed.
- The test output includes 5 pre-existing warnings: FastAPI startup-event deprecations and optional binary-extension warnings.

## Files Changed

- `apps/api/app/routes/chat.py`
- `apps/api/app/schemas.py`
- `apps/api/test_chat_learning_pipeline.py`
- `.superpowers/sdd/task-5-report.md` (this report; intentionally not staged for the Task 5 code commit)

## Self-Review

- `MessageResponse` additions are optional, preserving established response fields.
- DOK, theme, trace ID, timings, interaction, learning profile, and metrics are persisted after answer generation.
- The existing `GROQ_ERROR` early return remains, now with metadata and a `groq_error` metric record.
- The route test uses temporary SQLite/chat state and monkeypatches only external LLM/RAG behavior; it does not require ChromaDB, embeddings, Groq, or global data-directory writes.
- No changes were made to `.env.example` or `token_limits.json`.

## Reviewer Fixes

### TDD Evidence

1. Extended the route test before changing production code to require populated token metrics, deterministic route-level DOK classification, `persistence_error` status, and lazy student profile/subjects assertions.
2. RED: `python -m pytest apps/api/test_chat_learning_pipeline.py -q` produced 2 failures: `tokens_json` lacked `question_tokens`, and a forced interaction persistence failure was recorded as `success`.
3. GREEN: reused `llm_service._estimate_tokens` to persist question, history, context, prompt, answer, and total token estimates. The route now records `persistence_error` when learning persistence fails after answer generation.

### Verification

- `python -m pytest apps/api/test_chat_learning_pipeline.py -q`: 3 passed.
- `python -m pytest apps/api/test_chat_persistence.py apps/api/test_learning_store.py apps/api/test_dok_service.py apps/api/test_cognitive_progression_service.py apps/api/test_chat_learning_pipeline.py -q`: 29 passed.
- The same 5 existing FastAPI startup-event and optional binary-extension warnings remain.

### Fix Self-Review

- Tests patch `app.routes.chat.classify_dok` with a deterministic `DOKClassification`, avoiding configured Groq credentials.
- Normal-path metrics assert trace ID, success status, elapsed pipeline time, populated token estimates, and DOK/prompt/answer timings.
- Persistence failures preserve the response and record `persistence_error`; `GROQ_ERROR` retains its dedicated status.
- Lazy-created students are verified to have a profile ID and the route's authorized subject list.
