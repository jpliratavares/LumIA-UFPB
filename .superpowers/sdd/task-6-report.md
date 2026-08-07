# Task 6 Report: LLM Pedagogical Summary from Structured JSON

## Scope

Implemented the Task 6 prompt and LLM summary service only. No routes or cache integration were added.

## Files Created

- `apps/api/app/prompts/pedagogical_summary.py`
- `apps/api/app/services/pedagogical_summary_service.py`
- `apps/api/test_pedagogical_summary_service.py`

## Implementation

- Added `PEDAGOGICAL_SUMMARY_PROMPT_VERSION = "pedagogical_summary_prompt_v1"` and a SHA-256 prompt hash.
- Added `build_pedagogical_summary_messages(report_data)`.
- The prompt serializes an explicit allowlist of structured analytics keys only:
  `analytics_version`, `student`, `subject`, `period_days`, `evidence`,
  `dok_distribution`, `dok_trend`, `themes`, `activity`,
  `cognitive_profile`, and `alerts`.
- Added `generate_pedagogical_summary(report_data)`, using the existing `_get_groq_client` and `_call_groq` helpers with `temperature=0.2` and `max_tokens=900`.
- The service returns prompt/model provenance for successful and unavailable/error outcomes.
- Missing `GROQ_API_KEY` returns `summary_text: None` and `status: "llm_unavailable"`; it does not fabricate a report.

## TDD Evidence

1. Added the required tests before production files existed.
2. RED command:
   `python -m pytest apps/api/test_pedagogical_summary_service.py -q`
   failed during collection with `ImportError: cannot import name 'pedagogical_summary_service'`.
3. Added the minimal prompt and service implementation.
4. GREEN command:
   `python -m pytest apps/api/test_pedagogical_summary_service.py -q`
   completed with `3 passed in 0.10s`.

## Verification

- `python -m pytest apps/api/test_pedagogical_summary_service.py -q`: 3 passed.
- `python -m pytest apps/api/test_llm_groq_retry.py apps/api/test_learning_analytics_service.py -q`: 5 passed.
- `git diff --check`: the only reported issue is a pre-existing blank line at EOF in `.superpowers/sdd/task-4-report.md`; Task 6 files have no whitespace errors.

## Commit Scope

Only the three Task 6 production/test files are staged and committed. This report, all other `.superpowers/sdd` files, and `token_limits.json` are intentionally not staged.

## Review Fixes

- Replaced the shallow top-level allowlist with explicit schemas for every nested analytics object and record. The prompt now projects only scalar, report-defined fields and excludes raw `question` and `answer` values even when they appear under otherwise allowed keys.
- Updated the synchronous async wrapper to execute the coroutine in a separate thread when called from an active event loop, preserving the synchronous public API without invoking `asyncio.run()` in the caller's loop.

## Review TDD Evidence

1. Added failing regression tests for raw `question`/`answer` leakage nested in `student`, `subject`, `evidence`, `dok_distribution`, `dok_trend`, `themes`, `activity`, `cognitive_profile`, and `alerts`; and for invoking `generate_pedagogical_summary()` under `asyncio.run()`.
2. RED command: `python -m pytest apps/api/test_pedagogical_summary_service.py -q` failed with the nested raw fields present in the prompt and `RuntimeError: asyncio.run() cannot be called from a running event loop`.
3. GREEN command: `python -m pytest apps/api/test_pedagogical_summary_service.py -q` completed with `5 passed in 0.10s`.
4. Required verification: `python -m pytest apps/api/test_pedagogical_summary_service.py apps/api/test_llm_groq_retry.py apps/api/test_learning_analytics_service.py -q` completed with `10 passed in 0.55s`.
