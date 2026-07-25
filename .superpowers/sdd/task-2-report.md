# Task 2 Report: DOK Classifier and Prompt Modules

## Status

Completed Task 2 on `feature/dok-persistence-progression`.

## TDD Evidence

1. Created the four required heuristic fallback tests in `apps/api/test_dok_service.py` before production code.
2. RED command: `python -m pytest apps/api/test_dok_service.py -q`
   - Result: collection failed with `ModuleNotFoundError: No module named 'app.services.dok_service'`.
3. Implemented prompt modules and the deterministic DOK fallback classifier.
4. GREEN command: `python -m pytest apps/api/test_dok_service.py -q`
   - Result: `4 passed in 0.04s`.
5. Added the required Groq JSON parsing test before implementing the Groq path.
6. RED command: `python -m pytest apps/api/test_dok_service.py::test_dok_uses_groq_json_when_available -q`
   - Result: failed because the heuristic result returned confidence `0.8`, rather than Groq's `0.91`.
7. Implemented Groq JSON parsing with contract validation and exception fallback to the heuristic.

## Test Results

Focused verification command:

```powershell
python -m pytest apps/api/test_dok_service.py apps/api/test_llm_groq_retry.py apps/api/test_analytics_categorization.py -q
```

Result: `15 passed in 0.08s`.

## Files Changed

- Added `apps/api/app/prompts/__init__.py`.
- Added DOK, educational-answer, analytics, and cognitive-progression prompt modules.
- Added `apps/api/app/services/dok_service.py` with `DOKClassification` and `classify_dok`.
- Added `apps/api/test_dok_service.py`.
- Refactored `apps/api/app/services/llm_service.py` to consume educational-answer and analytics prompt helpers while retaining public signatures.

## Self-Review

- Heuristic rules evaluate in required DOK precedence: 4, 3, 2, then 1; unmatched questions default to DOK 2 with confidence `0.45`.
- Groq responses are accepted only when level is an integer in 1-4, confidence is numeric in 0-1, and rationale is a string; all exceptions use the heuristic fallback.
- Prompt extraction retains the existing user/system text and call parameters for educational answers and analytics topic extraction.
- `git diff --check` returned no whitespace errors.
- Pre-existing `.env.example` and `token_limits.json` changes were not modified or staged.
