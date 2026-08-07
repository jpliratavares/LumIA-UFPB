# Task 5 Report: LearningAnalyticsService Aggregations

## Status

DONE

## Scope Delivered

- Added `LearningAnalyticsService` and `ANALYTICS_VERSION = "pedagogical_analytics_v1"`.
- Added canonical teacher-subject authorization for professors and evidence-derived subject discovery for admins.
- Added dashboard, subject, student-list, and student-report aggregation boundaries.
- Derived all calculations exclusively from persisted interactions filtered by `learning_store.list_academic_interactions`, which returns only academic and learning-eligible rows.
- Added deterministic DOK distributions, trends, theme summaries, activity summaries, cognitive profiles, evidence provenance hashes, and alerts.
- Kept teacher, student, discipline, routes, frontend, and LLM summary behavior out of production scope.

## TDD Evidence

1. Added `apps/api/test_learning_analytics_service.py` before creating the service.
2. RED command: `python -m pytest apps/api/test_learning_analytics_service.py -q`.
3. RED result: collection failed with `ModuleNotFoundError: No module named 'app.services.learning_analytics_service'`.
4. Implemented the requested service boundary.
5. The supplied fixtures use timestamps `1000.0` and `1001.0`; the two period-sensitive tests freeze the service clock at `1001.0` so those exact values fall inside the specified 30-day window.
6. GREEN command: `python -m pytest apps/api/test_learning_analytics_service.py -q`.
7. GREEN result: `3 passed`.

## Verification

Command:

```powershell
python -m pytest apps/api/test_learning_analytics_service.py apps/api/test_subject_resolver.py apps/api/test_professor_subject_scope.py -q
```

Result: `10 passed in 0.51s`.

Production hardcoding check:

```powershell
rg -n -i "dorgival|lucasllira87|MODELAGEM_DE_DADOS" apps\api\app
```

Result: no prohibited production hardcoding found.

## Commit Scope

Only these task implementation files are staged and committed:

- `apps/api/app/services/learning_analytics_service.py`
- `apps/api/test_learning_analytics_service.py`

`token_limits.json` and all `.superpowers/sdd` files, including this report, remain unstaged.

## Concerns

`git diff --check` reports a pre-existing trailing blank-line warning in the user-modified `.superpowers/sdd/task-4-report.md`. It is unrelated to Task 5 and was not changed.

## Review Fix: SIGAA Section Scope

### Root Cause

`_subject_interactions` received only the canonical `subject_key`, which removed the authorized SIGAA code and class-section information before filtering persisted evidence. As a result, distinct explicit sections with the same canonical key were combined.

### TDD Evidence

1. Added `test_dashboard_scopes_sigaa_teacher_subject_to_matching_section` with T01, T02, and simple canonical persisted interactions for a T02 teacher.
2. RED command: `python -m pytest apps/api/test_learning_analytics_service.py -q`.
3. RED result: `1 failed, 3 passed`; expected `2` interactions but received `3`.
4. Updated `_subject_interactions` to retain the authorized subject reference and require matching SIGAA code and class section when the interaction also has both values.
5. Simple interaction labels without SIGAA metadata continue through canonical-key fallback.
6. Admin calls disable SIGAA section restriction so all canonical matching evidence remains visible.
7. GREEN command: `python -m pytest apps/api/test_learning_analytics_service.py -q`.
8. GREEN result: `4 passed in 0.74s`.

### Verification

```powershell
python -m pytest apps/api/test_learning_analytics_service.py apps/api/test_subject_resolver.py apps/api/test_professor_subject_scope.py -q
```

Result: `11 passed in 0.68s`.

### Commit Scope

Only `apps/api/app/services/learning_analytics_service.py` and `apps/api/test_learning_analytics_service.py` are staged for the review-fix commit. `token_limits.json` and `.superpowers/sdd` files remain unstaged.
