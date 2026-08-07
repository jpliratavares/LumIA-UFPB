# Task 7 Report: Report Cache Integration in LearningAnalyticsService

## Status

DONE

## Scope

Integrated the persisted pedagogical report cache and sanitized pedagogical
summary generation into `LearningAnalyticsService`. No API routes, frontend
changes, or analytics calculations were added.

## Implementation

- Added `LearningAnalyticsService.build_student_report(...)` with the required
  signature, including `force_rebuild`.
- Builds report data through the existing `build_student_report_data(...)`
  method, preserving LearningAnalyticsService as the source of analytics
  calculations.
- Looks up cache entries using `profile_id`, canonical `subject_key`, evidence
  `period_start` and `period_end`, `ANALYTICS_VERSION`, and
  `source_interaction_hash`.
- Returns cache hits with persisted report data, summary provenance,
  `cache_status="hit"`, and persisted `generated_at`; it does not call the
  LLM summary service.
- On cache miss or `force_rebuild=True`, generates a sanitized pedagogical
  summary, saves the derived report cache entry, and returns `cache_status` of
  `"miss"` or `"rebuilt"` respectively.
- Maps any non-success summary status to the cache status `"llm_error"`.

## TDD Evidence

### RED

Command:

```powershell
python -m pytest apps/api/test_learning_analytics_service.py -q
```

Result: `2 failed, 4 passed`.

Both new tests failed for the expected reason:

```text
AttributeError: 'LearningAnalyticsService' object has no attribute 'build_student_report'
```

### GREEN

Command:

```powershell
python -m pytest apps/api/test_learning_analytics_service.py apps/api/test_pedagogical_report_cache.py apps/api/test_pedagogical_summary_service.py -q
```

Result: `15 passed in 3.57s`.

## Tests Added

- `test_build_student_report_uses_cache_when_evidence_hash_matches`
  verifies a miss followed by a hit, persisted summary hydration, and exactly
  one summary-generation call.
- `test_force_rebuild_bypasses_valid_report_cache` verifies that a valid cache
  entry is bypassed, the summary is generated again, and the result reports
  `cache_status="rebuilt"`.

The new tests pin the service clock to `1001.0` so the existing seeded
interaction timestamps (`1000.0`) remain within the requested 30-day period.

## Files Changed

- `apps/api/app/services/learning_analytics_service.py`
- `apps/api/test_learning_analytics_service.py`

## Commit

`b9ee2fe feat: cache pedagogical analytics reports by evidence hash`

The commit includes only the two task code files above. This report and
existing `.superpowers/sdd/*` and `token_limits.json` worktree changes are
intentionally excluded.

## Concerns

- `git diff --check` reports an existing trailing blank-line warning in
  `.superpowers/sdd/task-4-report.md`; it is unrelated to Task 7 and was not
  changed.

## Review Fix

### Issue

Cache identity used evidence timestamp bounds, allowing reports requested for
different periods to share a cache entry when their evidence was identical.

### Fix

- Calculate the requested reporting window once in `build_student_report`.
- Pass that window through report-data interaction filtering and use its bounds
  for cache lookup and save.
- Keep evidence min/max timestamps unchanged in `report_data["evidence"]`.

### Regression Test

Added `test_build_student_report_caches_identical_evidence_by_requested_period`.
It verifies separate 7-day and 30-day summaries/cache rows with identical
evidence, followed by a cache hit for the repeated 7-day request.

### TDD Evidence

RED: `python -m pytest apps/api/test_learning_analytics_service.py -q`
returned `1 failed, 6 passed`; the 30-day request incorrectly returned a cache
hit.

GREEN: `python -m pytest apps/api/test_learning_analytics_service.py apps/api/test_pedagogical_report_cache.py apps/api/test_pedagogical_summary_service.py -q`
returned `16 passed in 1.04s`.

## Second Review Fix

### Issue

Cache identity used `time.time()`-derived requested-window bounds. Identical
requests made at different times therefore missed the cache and regenerated
the pedagogical summary.

### Fix

- Use the normalized `report_data["period_days"]` value as the stable cache
  `period_start` discriminator and `None` for `period_end`.
- Preserve evidence min/max timestamps in `report_data["evidence"]` without
  modification.
- Keep `force_rebuild` behavior unchanged.

### TDD Evidence

RED: `python -m pytest apps/api/test_learning_analytics_service.py -q`
returned `1 failed, 6 passed`: the second same-period request at `1002.0`
returned `cache_status == "miss"` after the first request at `1001.0`.

GREEN: `python -m pytest apps/api/test_learning_analytics_service.py apps/api/test_pedagogical_report_cache.py apps/api/test_pedagogical_summary_service.py -q`
returned `16 passed in 1.34s`.

### Regression Test

Renamed and extended
`test_build_student_report_uses_cache_when_evidence_hash_matches_across_clock_changes`
to verify the second same-period request hits the cache and invokes summary
generation only once even when time advances from `1001.0` to `1002.0`.
