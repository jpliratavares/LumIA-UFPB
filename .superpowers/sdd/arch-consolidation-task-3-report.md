# Task 3 Report: DOK Provenance and Conservative Fallback

## Status

Complete.

## RED

Command:

```bash
python -m pytest apps/api/test_dok_service.py apps/api/test_learning_store.py::test_student_interaction_round_trips_dok_provenance -q
```

Summary:

```text
5 failed, 23 passed in 0.47s
```

Expected failures observed:

- Heuristic fallback still returned DOK 4 for extended investigation prompts.
- `app.services.dok_service.GROQ_MODEL` was not available for provenance metadata.
- Store round-trip provenance test passed because the V3 columns already existed and were already persisted.

## GREEN

Command:

```bash
python -m pytest apps/api/test_dok_service.py apps/api/test_learning_store.py -q
```

Summary:

```text
51 passed in 5.81s
```

Additional verification:

```text
git diff --check -- apps/api/app/services/dok_service.py apps/api/app/prompts/dok.py apps/api/app/services/learning_store.py apps/api/app/routes/chat.py apps/api/test_dok_service.py apps/api/test_learning_store.py
exit 0, with only existing CRLF normalization warnings
```

## Commit

`2c76592d92a81946f5219809974d7bd14038c2b1` - `feat: persist dok scientific provenance`

## Changed Files

- `apps/api/app/prompts/dok.py`
- `apps/api/app/routes/chat.py`
- `apps/api/app/services/dok_service.py`
- `apps/api/app/services/learning_store.py`
- `apps/api/test_dok_service.py`
- `apps/api/test_learning_store.py`

## Implementation Summary

- Added `DOK_PROMPT_VERSION = "dok_prompt_v1"` and included it in the DOK system prompt.
- Added `DOK_METHODOLOGY_VERSION = "webb_dok_cognitive_load_v1"`.
- Extended `DOKClassification` with `methodology_version`, `prompt_version`, and `classifier_model`.
- Returned provenance metadata from Groq classification and heuristic fallback.
- Changed heuristic fallback to return only DOK 1 for clear direct recall or DOK 2 for all other fallback cases.
- Made DOK provenance fields optional keyword-only inputs in `save_student_interaction`, with legacy-safe internal defaults.
- Passed DOK provenance fields from `routes/chat.py` into `save_student_interaction` so actual chat pipeline persistence includes the metadata.

## Self-Review

- Public API response fields remain unchanged; `MessageResponse` still exposes only the existing DOK level/confidence, theme, model, trace, hits, answer, and log fields.
- Persistence schema was not changed because V3 provenance columns were already present.
- Existing fallback tests expecting DOK 4 were updated to the new conservative rule.
- Commit staging excluded `token_limits.json` and `.superpowers` files.

## Concerns

- `routes/chat.py` was included in the commit even though the brief's Step 5 add list omitted it, because the integration context explicitly said chat should pass DOK provenance fields if needed to persist provenance from the actual pipeline.
- Working tree still has pre-existing unstaged `token_limits.json` and untracked `.superpowers` files.

## Review Fix: Chat Test DOK Provenance

Changed files:

- `apps/api/test_chat_learning_pipeline.py`

Test command:

```bash
python -m pytest apps/api/test_chat_learning_pipeline.py apps/api/test_dok_service.py apps/api/test_learning_store.py -q
```

Output summary:

```text
59 passed, 5 warnings in 17.87s
```

Commit:

`b9ebc71037f2548372dffc788512407707e25f44` - `fix: update chat tests for dok provenance`

Self-review:

- The shared chat test fake now constructs `DOKClassification` with explicit scientifically traceable test provenance.
- The main chat persistence integration test now asserts the DOK provenance fields persisted by the route.
- Public API behavior was unchanged; assertions remain against persistence rows, not new response fields.
- Commit staging included only `apps/api/test_chat_learning_pipeline.py`; `token_limits.json` and `.superpowers` scratch files were not staged.
