4952bd1 feat: rebuild profiles from academic profile evidence
 .../app/services/cognitive_progression_service.py  |  13 +-
 apps/api/app/services/learning_store.py            |  70 +++++++--
 apps/api/test_cognitive_progression_service.py     |  11 ++
 apps/api/test_learning_store.py                    | 172 +++++++++++++++++++++
 4 files changed, 253 insertions(+), 13 deletions(-)
diff --git a/apps/api/app/services/cognitive_progression_service.py b/apps/api/app/services/cognitive_progression_service.py
index 4cde460..3aec8c1 100644
--- a/apps/api/app/services/cognitive_progression_service.py
+++ b/apps/api/app/services/cognitive_progression_service.py
@@ -1,14 +1,12 @@
 """Deterministic cognitive progression summaries for stored DOK interactions."""
 
-import time
-
 
 _DOK_LEVELS = (1, 2, 3, 4)
 _ANALYSIS_VERSION = "cognitive_progression_v1"
 
 
 def _levels(interactions: list[dict]) -> list[int]:
     levels = []
     for interaction in interactions:
         level = interaction["dok_level"]
         if type(level) is not int or level not in _DOK_LEVELS:
@@ -53,26 +51,35 @@ def _observations(trend: str, dominant_level: int | None) -> list[str]:
         observations.append("As interacoes recentes indicam aumento na complexidade DOK.")
     elif trend == "downward":
         observations.append("As interacoes recentes indicam reducao na complexidade DOK.")
     elif trend == "stable":
         observations.append("As interacoes recentes indicam estabilidade na complexidade DOK.")
     else:
         observations.append("Mais interacoes sao necessarias para identificar uma tendencia DOK.")
     return observations
 
 
+def _analyzed_at(interactions: list[dict]) -> float:
+    timestamps = [
+        float(interaction["timestamp"])
+        for interaction in interactions
+        if interaction.get("timestamp") is not None
+    ]
+    return max(timestamps) if timestamps else 0.0
+
+
 def analyze_cognitive_progression(interactions: list[dict]) -> dict:
     """Summarize DOK distribution, dominant level, and recent progression."""
     levels = _levels(interactions)
     distribution = build_dok_distribution(interactions)
     dominant_level = max(_DOK_LEVELS, key=lambda level: (distribution["counts"][str(level)], level)) if levels else None
     trend = _trend(levels)
 
     return {
         "analysis_version": _ANALYSIS_VERSION,
-        "analyzed_at": time.time(),
+        "analyzed_at": _analyzed_at(interactions),
         "sample_size": len(levels),
         "dominant_level": dominant_level,
         "trend": trend,
         "distribution": distribution,
         "observations": _observations(trend, dominant_level),
     }
diff --git a/apps/api/app/services/learning_store.py b/apps/api/app/services/learning_store.py
index a3b893a..ee5698e 100644
--- a/apps/api/app/services/learning_store.py
+++ b/apps/api/app/services/learning_store.py
@@ -1,10 +1,11 @@
+import hashlib
 import json
 import sqlite3
 import time
 import uuid
 from pathlib import Path
 
 from app.config import LEARNING_DB_PATH
 
 
 _db_path = Path(LEARNING_DB_PATH)
@@ -751,20 +752,43 @@ def list_student_interactions_by_profile_id(
                 ORDER BY timestamp DESC
                 LIMIT ?
             )
             ORDER BY timestamp ASC
             """,
             (profile_id, effective_limit),
         ).fetchall()
         return [dict(row) for row in rows]
 
 
+def list_academic_interactions_by_profile_id(
+    profile_id: str, limit: int | None = None
+) -> list[dict]:
+    effective_limit = -1 if limit is None else max(0, limit)
+    with _connect() as connection:
+        rows = connection.execute(
+            """
+            SELECT * FROM (
+                SELECT *
+                FROM student_interactions
+                WHERE profile_id = ?
+                  AND interaction_type = 'academic'
+                  AND learning_eligible = 1
+                ORDER BY timestamp DESC, id DESC
+                LIMIT ?
+            )
+            ORDER BY timestamp ASC, id ASC
+            """,
+            (profile_id, effective_limit),
+        ).fetchall()
+        return [dict(row) for row in rows]
+
+
 def list_student_interactions(student_id: str, limit: int | None = 100) -> list[dict]:
     profile_id = resolve_profile_id(student_id)
     if profile_id is None:
         return []
     return list_student_interactions_by_profile_id(profile_id, limit=limit)
 
 
 def save_student_learning_profile(
     student_id: str,
     profile_id: str,
@@ -818,55 +842,81 @@ def get_student_learning_profile_by_profile_id(profile_id: str) -> dict | None:
         )
 
 
 def get_student_learning_profile(student_id: str) -> dict | None:
     profile_id = resolve_profile_id(student_id)
     if profile_id is None:
         return None
     return get_student_learning_profile_by_profile_id(profile_id)
 
 
-def rebuild_learning_profile(
-    student_id: str,
+def _source_interaction_hash(interactions: list[dict]) -> str:
+    source_rows = [
+        {
+            "interaction_id": interaction["interaction_id"],
+            "dok_level": interaction["dok_level"],
+            "dok_confidence": interaction["dok_confidence"],
+            "dok_source": interaction["dok_source"],
+            "timestamp": interaction["timestamp"],
+        }
+        for interaction in interactions
+    ]
+    payload = json.dumps(source_rows, ensure_ascii=False, separators=(",", ":"))
+    return hashlib.sha256(payload.encode("utf-8")).hexdigest()
+
+
+def rebuild_learning_profile_by_profile_id(
+    profile_id: str,
     model: str | None,
     lumia_version: str | None,
 ) -> dict | None:
     from app.services.cognitive_progression_service import (
         analyze_cognitive_progression,
         build_dok_distribution,
     )
 
-    profile_id = resolve_profile_id(student_id)
-    if profile_id is None:
+    student = get_student_by_profile_id(profile_id)
+    if student is None:
         return None
 
-    student = get_student_by_profile_id(profile_id)
-    interactions = [
-        interaction
-        for interaction in list_student_interactions_by_profile_id(profile_id, limit=None)
-        if interaction.get("learning_eligible") == 1
-    ]
+    interactions = list_academic_interactions_by_profile_id(profile_id, limit=None)
     cognitive_profile = analyze_cognitive_progression(interactions)
     dok_distribution = build_dok_distribution(interactions)
     return save_student_learning_profile(
         student_id=student["student_id"],
         profile_id=profile_id,
         cognitive_profile=cognitive_profile,
         dok_distribution=dok_distribution,
         analysis_version=cognitive_profile["analysis_version"],
         model=model,
         lumia_version=lumia_version,
         source_interaction_count=len(interactions),
+        source_interaction_hash=_source_interaction_hash(interactions),
         computed_at=time.time(),
     )
 
 
+def rebuild_learning_profile(
+    student_id: str,
+    model: str | None,
+    lumia_version: str | None,
+) -> dict | None:
+    profile_id = resolve_profile_id(student_id)
+    if profile_id is None:
+        return None
+    return rebuild_learning_profile_by_profile_id(
+        profile_id,
+        model=model,
+        lumia_version=lumia_version,
+    )
+
+
 def save_pipeline_metrics(
     trace_id: str,
     student_id: str,
     chat_id: str | None,
     subject: str | None,
     pipeline_times: dict,
     tokens: dict,
     processing_times: dict,
     status: str,
     model: str | None,
diff --git a/apps/api/test_cognitive_progression_service.py b/apps/api/test_cognitive_progression_service.py
index fbc7db4..cb58a4e 100644
--- a/apps/api/test_cognitive_progression_service.py
+++ b/apps/api/test_cognitive_progression_service.py
@@ -32,20 +32,31 @@ def test_analyzer_reports_dominant_level_and_recent_upward_trend():
         interaction(3),
     ])
 
     assert result["analysis_version"] == "cognitive_progression_v1"
     assert result["dominant_level"] == 3
     assert result["trend"] == "upward"
     assert result["sample_size"] == 5
     assert result["observations"]
 
 
+def test_analyzer_is_deterministic_for_same_input_rows():
+    interactions = [
+        interaction(1),
+        interaction(2),
+        interaction(3),
+        interaction(4),
+    ]
+
+    assert analyze_cognitive_progression(interactions) == analyze_cognitive_progression(interactions)
+
+
 @pytest.mark.parametrize("level", [0, 5, "2.9", True, False])
 def test_invalid_dok_levels_are_rejected(level):
     with pytest.raises(ValueError):
         build_dok_distribution([interaction(level)])
 
     with pytest.raises(ValueError):
         analyze_cognitive_progression([interaction(level)])
 
 
 def test_empty_input_returns_empty_distribution_and_insufficient_data():
diff --git a/apps/api/test_learning_store.py b/apps/api/test_learning_store.py
index 4a096f2..edd018a 100644
--- a/apps/api/test_learning_store.py
+++ b/apps/api/test_learning_store.py
@@ -365,20 +365,192 @@ def test_rebuild_learning_profile_uses_complete_interaction_history(tmp_path):
 
     assert json.loads(rebuilt["dok_distribution_json"])["total"] == 105
     assert json.loads(rebuilt["dok_distribution_json"])["counts"] == {
         "1": 5,
         "2": 100,
         "3": 0,
         "4": 0,
     }
 
 
+def test_profile_rebuild_uses_only_learning_eligible_academic_interactions(tmp_path):
+    learning_store.init_learning_store(tmp_path / "learning.sqlite3")
+    student = learning_store.upsert_student("alice", "alice.sigaa", "Alice", "student", [])
+
+    learning_store.save_student_interaction(
+        student_id="alice",
+        profile_id=student["profile_id"],
+        chat_id="chat-1",
+        question="Oi",
+        answer="Ola",
+        dok_level=1,
+        dok_confidence=0.6,
+        interaction_type="operational",
+        interaction_type_confidence=0.9,
+        interaction_type_reason="greeting",
+        learning_eligible=False,
+        theme=None,
+        subject="CALCULO_I",
+        model="test-model",
+        lumia_version="test-version",
+        trace_id="trace-operational",
+    )
+    learning_store.save_student_interaction(
+        student_id="alice",
+        profile_id=student["profile_id"],
+        chat_id="chat-1",
+        question="O que e derivada?",
+        answer="Answer",
+        dok_level=1,
+        dok_confidence=0.6,
+        interaction_type="academic",
+        interaction_type_confidence=0.9,
+        interaction_type_reason="academic content",
+        learning_eligible=True,
+        theme=None,
+        subject="CALCULO_I",
+        model="test-model",
+        lumia_version="test-version",
+        trace_id="trace-academic",
+    )
+
+    profile = learning_store.rebuild_learning_profile_by_profile_id(
+        student["profile_id"],
+        model="test-model",
+        lumia_version="test-version",
+    )
+
+    assert json.loads(profile["dok_distribution_json"])["total"] == 1
+    assert profile["source_interaction_count"] == 1
+
+
+def test_list_academic_interactions_by_profile_id_filters_and_orders_evidence(tmp_path):
+    learning_store.init_learning_store(tmp_path / "learning.sqlite3")
+    student = learning_store.upsert_student("alice", "alice.sigaa", "Alice", "student", [])
+    profile_id = student["profile_id"]
+
+    learning_store.save_student_interaction(
+        student_id="alice",
+        profile_id=profile_id,
+        chat_id="chat-1",
+        question="Operational but eligible",
+        answer="Answer",
+        dok_level=4,
+        dok_confidence=0.6,
+        interaction_type="operational",
+        learning_eligible=True,
+        theme=None,
+        subject="CALCULO_I",
+        model="test-model",
+        lumia_version="test-version",
+        trace_id="trace-operational",
+        timestamp=1.0,
+    )
+    second = learning_store.save_student_interaction(
+        student_id="alice",
+        profile_id=profile_id,
+        chat_id="chat-1",
+        question="Second academic",
+        answer="Answer",
+        dok_level=2,
+        dok_confidence=0.6,
+        interaction_type="academic",
+        learning_eligible=True,
+        theme=None,
+        subject="CALCULO_I",
+        model="test-model",
+        lumia_version="test-version",
+        trace_id="trace-second",
+        timestamp=3.0,
+    )
+    first = learning_store.save_student_interaction(
+        student_id="alice",
+        profile_id=profile_id,
+        chat_id="chat-1",
+        question="First academic",
+        answer="Answer",
+        dok_level=1,
+        dok_confidence=0.6,
+        interaction_type="academic",
+        learning_eligible=True,
+        theme=None,
+        subject="CALCULO_I",
+        model="test-model",
+        lumia_version="test-version",
+        trace_id="trace-first",
+        timestamp=2.0,
+    )
+    learning_store.save_student_interaction(
+        student_id="alice",
+        profile_id=profile_id,
+        chat_id="chat-1",
+        question="Academic but ineligible",
+        answer="Answer",
+        dok_level=3,
+        dok_confidence=0.6,
+        interaction_type="academic",
+        learning_eligible=False,
+        theme=None,
+        subject="CALCULO_I",
+        model="test-model",
+        lumia_version="test-version",
+        trace_id="trace-ineligible",
+        timestamp=4.0,
+    )
+
+    interactions = learning_store.list_academic_interactions_by_profile_id(profile_id, limit=None)
+
+    assert [interaction["interaction_id"] for interaction in interactions] == [
+        first["interaction_id"],
+        second["interaction_id"],
+    ]
+
+
+def test_profile_rebuild_persists_stable_source_interaction_hash(tmp_path):
+    learning_store.init_learning_store(tmp_path / "learning.sqlite3")
+    student = learning_store.upsert_student("alice", "alice.sigaa", "Alice", "student", [])
+    profile_id = student["profile_id"]
+    learning_store.save_student_interaction(
+        student_id="alice",
+        profile_id=profile_id,
+        chat_id="chat-1",
+        question="O que e derivada?",
+        answer="Answer",
+        dok_level=1,
+        dok_confidence=0.6,
+        dok_source="test",
+        interaction_type="academic",
+        learning_eligible=True,
+        theme=None,
+        subject="CALCULO_I",
+        model="test-model",
+        lumia_version="test-version",
+        trace_id="trace-academic",
+        timestamp=1.0,
+    )
+
+    first_profile = learning_store.rebuild_learning_profile_by_profile_id(
+        profile_id,
+        model="test-model",
+        lumia_version="test-version",
+    )
+    second_profile = learning_store.rebuild_learning_profile_by_profile_id(
+        profile_id,
+        model="test-model",
+        lumia_version="test-version",
+    )
+
+    assert first_profile["source_interaction_hash"]
+    assert len(first_profile["source_interaction_hash"]) == 64
+    assert first_profile["source_interaction_hash"] == second_profile["source_interaction_hash"]
+
+
 def test_rebuild_learning_profile_returns_none_for_unknown_student(tmp_path):
     learning_store.init_learning_store(tmp_path / "learning.sqlite3")
 
     rebuilt = learning_store.rebuild_learning_profile(
         "missing",
         model="test-model",
         lumia_version="test-version",
     )
 
     assert rebuilt is None
