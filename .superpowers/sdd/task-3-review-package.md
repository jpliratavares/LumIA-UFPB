# Review Package Task 3

## Base
e910af2

## Head
12cb7f2373abb7af825e4c7525b03c0c55a18fdf

## Commits
12cb7f2 feat: add cognitive progression analyzer

## Stat
 .../app/services/cognitive_progression_service.py  | 68 ++++++++++++++++++++++
 apps/api/test_cognitive_progression_service.py     | 37 ++++++++++++
 2 files changed, 105 insertions(+)

## Diff
diff --git a/apps/api/app/services/cognitive_progression_service.py b/apps/api/app/services/cognitive_progression_service.py
new file mode 100644
index 0000000..5153c77
--- /dev/null
+++ b/apps/api/app/services/cognitive_progression_service.py
@@ -0,0 +1,68 @@
+"""Deterministic cognitive progression summaries for stored DOK interactions."""
+
+
+_DOK_LEVELS = (1, 2, 3, 4)
+_ANALYSIS_VERSION = "cognitive_progression_v1"
+
+
+def _levels(interactions: list[dict]) -> list[int]:
+    return [int(interaction["dok_level"]) for interaction in interactions]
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
+def _observations(distribution: dict, trend: str, dominant_level: int | None) -> list[str]:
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
+        "observations": _observations(distribution, trend, dominant_level),
+    }
diff --git a/apps/api/test_cognitive_progression_service.py b/apps/api/test_cognitive_progression_service.py
new file mode 100644
index 0000000..bd43845
--- /dev/null
+++ b/apps/api/test_cognitive_progression_service.py
@@ -0,0 +1,37 @@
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
+    assert result["dominant_level"] == 1 or result["dominant_level"] == 3
+    assert result["trend"] == "upward"
+    assert result["sample_size"] == 5
+    assert result["observations"]
