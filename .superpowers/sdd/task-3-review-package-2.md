# Review Package Task 3 Re-review

## Base
e910af2

## Head
d23723cca43432b3af43e9dd926c6b9454ad0295

## Commits
d23723c fix: enforce cognitive progression dok levels
12cb7f2 feat: add cognitive progression analyzer

## Stat
 .../app/services/cognitive_progression_service.py  | 74 ++++++++++++++++++
 apps/api/test_cognitive_progression_service.py     | 91 ++++++++++++++++++++++
 2 files changed, 165 insertions(+)

## Diff
diff --git a/apps/api/app/services/cognitive_progression_service.py b/apps/api/app/services/cognitive_progression_service.py
new file mode 100644
index 0000000..ce8f5e3
--- /dev/null
+++ b/apps/api/app/services/cognitive_progression_service.py
@@ -0,0 +1,74 @@
+"""Deterministic cognitive progression summaries for stored DOK interactions."""
+
+
+_DOK_LEVELS = (1, 2, 3, 4)
+_ANALYSIS_VERSION = "cognitive_progression_v1"
+
+
+def _levels(interactions: list[dict]) -> list[int]:
+    levels = []
+    for interaction in interactions:
+        level = interaction["dok_level"]
+        if type(level) is not int or level not in _DOK_LEVELS:
+            raise ValueError("dok_level must be a non-boolean integer from 1 to 4")
+        levels.append(level)
+    return levels
+
+
+def build_dok_distribution(interactions: list[dict]) -> dict:
+    """Return counts and percentages for DOK levels one through four."""
+    levels = _levels(interactions)
+    counts = {str(level): levels.count(level) for level in _DOK_LEVELS}
+    total = len(levels)
+    percentages = {
+        str(level): round(counts[str(level)] * 100.0 / total, 2) if total else 0.0
+        for level in _DOK_LEVELS
+    }
+    return {"total": total, "counts": counts, "percentages": percentages}
+
+
+def _trend(levels: list[int]) -> str:
+    if len(levels) < 3:
+        return "insufficient_data"
+
+    midpoint = len(levels) // 2
+    first_half = levels[:midpoint]
+    last_half = levels[midpoint:]
+    difference = sum(last_half) / len(last_half) - sum(first_half) / len(first_half)
+    if difference >= 0.5:
+        return "upward"
+    if difference <= -0.5:
+        return "downward"
+    return "stable"
+
+
+def _observations(trend: str, dominant_level: int | None) -> list[str]:
+    observations = []
+    if dominant_level is not None:
+        observations.append(f"DOK {dominant_level} is the most frequent level.")
+    if trend == "upward":
+        observations.append("Recent interactions show an upward DOK trend.")
+    elif trend == "downward":
+        observations.append("Recent interactions show a downward DOK trend.")
+    elif trend == "stable":
+        observations.append("Recent interactions show a stable DOK trend.")
+    else:
+        observations.append("More interactions are needed to identify a DOK trend.")
+    return observations
+
+
+def analyze_cognitive_progression(interactions: list[dict]) -> dict:
+    """Summarize DOK distribution, dominant level, and recent progression."""
+    levels = _levels(interactions)
+    distribution = build_dok_distribution(interactions)
+    dominant_level = max(_DOK_LEVELS, key=lambda level: (distribution["counts"][str(level)], level)) if levels else None
+    trend = _trend(levels)
+
+    return {
+        "analysis_version": _ANALYSIS_VERSION,
+        "sample_size": len(levels),
+        "dominant_level": dominant_level,
+        "trend": trend,
+        "distribution": distribution,
+        "observations": _observations(trend, dominant_level),
+    }
diff --git a/apps/api/test_cognitive_progression_service.py b/apps/api/test_cognitive_progression_service.py
new file mode 100644
index 0000000..73c4485
--- /dev/null
+++ b/apps/api/test_cognitive_progression_service.py
@@ -0,0 +1,91 @@
+import pytest
+
+from app.services.cognitive_progression_service import (
+    analyze_cognitive_progression,
+    build_dok_distribution,
+)
+
+
+def interaction(level):
+    return {"dok_level": level, "dok_confidence": 0.8}
+
+
+def test_build_dok_distribution_counts_and_percentages():
+    distribution = build_dok_distribution([
+        interaction(1),
+        interaction(2),
+        interaction(2),
+        interaction(3),
+    ])
+
+    assert distribution["total"] == 4
+    assert distribution["counts"] == {"1": 1, "2": 2, "3": 1, "4": 0}
+    assert distribution["percentages"]["2"] == 50.0
+
+
+def test_analyzer_reports_dominant_level_and_recent_upward_trend():
+    result = analyze_cognitive_progression([
+        interaction(1),
+        interaction(1),
+        interaction(2),
+        interaction(3),
+        interaction(3),
+    ])
+
+    assert result["analysis_version"] == "cognitive_progression_v1"
+    assert result["dominant_level"] == 3
+    assert result["trend"] == "upward"
+    assert result["sample_size"] == 5
+    assert result["observations"]
+
+
+@pytest.mark.parametrize("level", [0, 5, "2.9", True, False])
+def test_invalid_dok_levels_are_rejected(level):
+    with pytest.raises(ValueError):
+        build_dok_distribution([interaction(level)])
+
+    with pytest.raises(ValueError):
+        analyze_cognitive_progression([interaction(level)])
+
+
+def test_empty_input_returns_empty_distribution_and_insufficient_data():
+    distribution = build_dok_distribution([])
+    result = analyze_cognitive_progression([])
+
+    assert distribution == {
+        "total": 0,
+        "counts": {"1": 0, "2": 0, "3": 0, "4": 0},
+        "percentages": {"1": 0.0, "2": 0.0, "3": 0.0, "4": 0.0},
+    }
+    assert result["dominant_level"] is None
+    assert result["trend"] == "insufficient_data"
+
+
+def test_two_interactions_have_insufficient_data_for_trend():
+    result = analyze_cognitive_progression([interaction(1), interaction(4)])
+
+    assert result["trend"] == "insufficient_data"
+
+
+def test_analyzer_reports_downward_trend():
+    result = analyze_cognitive_progression([
+        interaction(4),
+        interaction(4),
+        interaction(3),
+        interaction(1),
+        interaction(1),
+    ])
+
+    assert result["trend"] == "downward"
+
+
+def test_analyzer_reports_stable_trend():
+    result = analyze_cognitive_progression([
+        interaction(2),
+        interaction(3),
+        interaction(2),
+        interaction(3),
+        interaction(2),
+    ])
+
+    assert result["trend"] == "stable"
