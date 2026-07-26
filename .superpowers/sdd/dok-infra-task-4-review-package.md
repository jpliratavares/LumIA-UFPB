# Review Package DOK Infra Task 4

## Base
97d10e7

## Head
ca0e09f20ec6ff4b365549cecd285eeea8f06da6

## Commits
ca0e09f feat: rebuild learning profile cache

## Stat
 apps/api/app/services/learning_store.py | 28 ++++++++++++++++++++++++++++
 apps/api/test_learning_store.py         | 31 +++++++++++++++++++++++++++++++
 2 files changed, 59 insertions(+)

## Diff
diff --git a/apps/api/app/services/learning_store.py b/apps/api/app/services/learning_store.py
index 1a7d085..44557ac 100644
--- a/apps/api/app/services/learning_store.py
+++ b/apps/api/app/services/learning_store.py
@@ -232,20 +232,48 @@ def save_student_learning_profile(
 
 def get_student_learning_profile(student_id: str) -> dict | None:
     with _connect() as connection:
         return _row_to_dict(
             connection.execute(
                 "SELECT * FROM student_learning_profiles WHERE student_id = ?", (student_id,)
             ).fetchone()
         )
 
 
+def rebuild_learning_profile(
+    student_id: str,
+    model: str | None,
+    lumia_version: str | None,
+) -> dict | None:
+    from app.services.cognitive_progression_service import (
+        analyze_cognitive_progression,
+        build_dok_distribution,
+    )
+
+    student = get_student(student_id)
+    if student is None:
+        return None
+
+    interactions = list_student_interactions(student_id)
+    cognitive_profile = analyze_cognitive_progression(interactions)
+    dok_distribution = build_dok_distribution(interactions)
+    return save_student_learning_profile(
+        student_id=student_id,
+        profile_id=student["profile_id"],
+        cognitive_profile=cognitive_profile,
+        dok_distribution=dok_distribution,
+        analysis_version=cognitive_profile["analysis_version"],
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
diff --git a/apps/api/test_learning_store.py b/apps/api/test_learning_store.py
index 99729c5..cd33a6a 100644
--- a/apps/api/test_learning_store.py
+++ b/apps/api/test_learning_store.py
@@ -209,20 +209,51 @@ def test_learning_profile_and_pipeline_metrics_round_trip_json(tmp_path):
     assert json.loads(profile["dok_distribution_json"]) == {"counts": {"1": 2, "2": 1}}
     with sqlite3.connect(db_path) as connection:
         row = connection.execute(
             "select pipeline_times_json, tokens_json, processing_times_json from pipeline_metrics"
         ).fetchone()
     assert json.loads(row[0]) == {"total": 1.2}
     assert json.loads(row[1]) == {"prompt": 10}
     assert json.loads(metrics["processing_times_json"]) == {"retrieval": 0.2}
 
 
+def test_learning_profile_is_rebuildable_cache_from_interactions(tmp_path):
+    learning_store.init_learning_store(tmp_path / "learning.sqlite3")
+    student = learning_store.upsert_student(
+        "alice", "alice.sigaa", "Alice", "student", ["CALCULO_I"]
+    )
+    learning_store.save_student_interaction(
+        student_id="alice",
+        profile_id=student["profile_id"],
+        chat_id="chat-1",
+        question="O que e derivada?",
+        answer="Answer",
+        dok_level=1,
+        dok_confidence=0.6,
+        theme=None,
+        subject="CALCULO_I",
+        model="test-model",
+        lumia_version="test-version",
+        trace_id="trace-1",
+    )
+
+    rebuilt = learning_store.rebuild_learning_profile(
+        "alice",
+        model="test-model",
+        lumia_version="test-version",
+    )
+
+    assert rebuilt["profile_id"] == student["profile_id"]
+    assert rebuilt["analysis_version"] == "cognitive_progression_v1"
+    assert json.loads(rebuilt["dok_distribution_json"])["total"] == 1
+
+
 def test_foreign_keys_reject_orphan_interaction_and_profile(tmp_path):
     learning_store.init_learning_store(tmp_path / "learning.sqlite3")
 
     with pytest.raises(sqlite3.IntegrityError):
         learning_store.save_student_interaction(
             student_id="missing",
             profile_id="missing-profile",
             chat_id="chat-1",
             question="Question",
             answer="Answer",
