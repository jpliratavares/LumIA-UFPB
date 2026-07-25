### Task 3: Cognitive Progression Analyzer V1

**Files:**
- Create: `apps/api/app/services/cognitive_progression_service.py`
- Create: `apps/api/test_cognitive_progression_service.py`

**Interfaces:**
- Consumes: interaction dictionaries from `learning_store.list_student_interactions()`
- Produces: `analyze_cognitive_progression(interactions: list[dict]) -> dict`
- Produces: `build_dok_distribution(interactions: list[dict]) -> dict`

- [ ] **Step 1: Write failing analyzer tests**

Create `apps/api/test_cognitive_progression_service.py`:

```python
from app.services.cognitive_progression_service import (
    analyze_cognitive_progression,
    build_dok_distribution,
)


def interaction(level):
    return {"dok_level": level, "dok_confidence": 0.8}


def test_build_dok_distribution_counts_and_percentages():
    distribution = build_dok_distribution([
        interaction(1),
        interaction(2),
        interaction(2),
        interaction(3),
    ])

    assert distribution["total"] == 4
    assert distribution["counts"] == {"1": 1, "2": 2, "3": 1, "4": 0}
    assert distribution["percentages"]["2"] == 50.0


def test_analyzer_reports_dominant_level_and_recent_upward_trend():
    result = analyze_cognitive_progression([
        interaction(1),
        interaction(1),
        interaction(2),
        interaction(3),
        interaction(3),
    ])

    assert result["analysis_version"] == "cognitive_progression_v1"
    assert result["dominant_level"] == 1 or result["dominant_level"] == 3
    assert result["trend"] == "upward"
    assert result["sample_size"] == 5
    assert result["observations"]
```

- [ ] **Step 2: Run tests and verify RED**

Run: `python -m pytest apps/api/test_cognitive_progression_service.py -q`

Expected: FAIL with missing module.

- [ ] **Step 3: Implement analyzer**

Implement deterministic distribution and observations. Trend rules:

- `insufficient_data` when fewer than 3 interactions.
- `upward` when average of last half is at least `0.5` higher than first half.
- `downward` when average of last half is at least `0.5` lower.
- `stable` otherwise.

Dominant level should select the highest count; on ties select the higher DOK level to avoid hiding progression.

- [ ] **Step 4: Run analyzer tests**

Run: `python -m pytest apps/api/test_cognitive_progression_service.py -q`

Expected: PASS.

- [ ] **Step 5: Commit**

Run:

```bash
git add apps/api/app/services/cognitive_progression_service.py apps/api/test_cognitive_progression_service.py
git commit -m "feat: add cognitive progression analyzer"
```


