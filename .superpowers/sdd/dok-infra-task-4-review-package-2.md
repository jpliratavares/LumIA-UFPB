# Review Package Task 4 Re-review

Base: 97d10e7
Head: 4c46e4efe34ef905b8406331fc37f5ee823091e8


## Commits

4c46e4e fix: rebuild learning profile from full history
ca0e09f feat: rebuild learning profile cache

## Diff Stat

 .superpowers/sdd/dok-infra-task-4-report.md | 68 ++++++++++++++++++++++++
 apps/api/app/services/learning_store.py     | 33 +++++++++++-
 apps/api/test_learning_store.py             | 81 +++++++++++++++++++++++++++++
 3 files changed, 180 insertions(+), 2 deletions(-)

## Diff
```diff
diff --git a/.superpowers/sdd/dok-infra-task-4-report.md b/.superpowers/sdd/dok-infra-task-4-report.md
new file mode 100644
index 0000000..30a6351
--- /dev/null
+++ b/.superpowers/sdd/dok-infra-task-4-report.md
@@ -0,0 +1,68 @@
+# Task 4 Report: Learning Profile as Derived Cache
+
+## Status
+
+Implemented `rebuild_learning_profile(student_id, model, lumia_version)` in
+`apps/api/app/services/learning_store.py`.
+
+The helper returns `None` when the student does not exist. For an existing
+student, it reads stored interactions, derives the cognitive profile and DOK
+distribution, persists the `student_learning_profiles` cache, and returns the
+saved row. Cognitive progression imports are local to the helper to avoid a
+circular dependency.
+
+## Tests
+
+Added the required rebuild-cache integration test to
+`apps/api/test_learning_store.py`.
+
+RED verification:
+
+```text
+AttributeError: module 'app.services.learning_store' has no attribute
+'rebuild_learning_profile'
+```
+
+GREEN verification:
+
+```text
+python -m pytest apps/api/test_learning_store.py apps/api/test_cognitive_progression_service.py -q
+23 passed in 1.20s
+```
+
+## Concerns
+
+None.
+
+## Review Fixes
+
+### Changed Files
+
+- `apps/api/app/services/learning_store.py`
+- `apps/api/test_learning_store.py`
+- `.superpowers/sdd/dok-infra-task-4-report.md`
+
+### Fix
+
+`rebuild_learning_profile()` now reads the complete `student_interactions`
+history by requesting an unbounded interaction list. The public default remains
+the existing 100-row most-recent window for callers that do not request the
+unbounded read.
+
+Added regression coverage that confirms rebuilding from 105 interactions
+persists a distribution totaling 105, plus coverage that rebuilding an unknown
+student returns `None`.
+
+### Test Command and Output
+
+```text
+python -m pytest apps/api/test_learning_store.py apps/api/test_cognitive_progression_service.py -q
+25 passed in 2.01s
+```
+
+### Self-Review
+
+Confirmed the profile remains a derived cache: rebuilding only reads
+`student_interactions`, derives cognitive data, and writes the profile cache.
+The existing default interaction-list behavior remains unchanged for unrelated
+callers.
diff --git a/apps/api/app/services/learning_store.py b/apps/api/app/services/learning_store.py
index 1a7d085..0615f16 100644
--- a/apps/api/app/services/learning_store.py
+++ b/apps/api/app/services/learning_store.py
@@ -169,34 +169,35 @@ def save_student_interaction(
              confidence, theme, subject, timestamp if timestamp is not None else time.time(),
              model, lumia_version, trace_id),
         )
         return _row_to_dict(
             connection.execute(
                 "SELECT * FROM student_interactions WHERE interaction_id = ?", (interaction_id,)
             ).fetchone()
         )
 
 
-def list_student_interactions(student_id: str, limit: int = 100) -> list[dict]:
+def list_student_interactions(student_id: str, limit: int | None = 100) -> list[dict]:
+    effective_limit = -1 if limit is None else max(0, limit)
     with _connect() as connection:
         rows = connection.execute(
             """
             SELECT * FROM (
                 SELECT *
                 FROM student_interactions
                 WHERE student_id = ?
                 ORDER BY timestamp DESC
                 LIMIT ?
             )
             ORDER BY timestamp ASC
             """,
-            (student_id, max(0, limit)),
+            (student_id, effective_limit),
         ).fetchall()
         return [dict(row) for row in rows]
 
 
 def save_student_learning_profile(
     student_id: str,
     profile_id: str,
     cognitive_profile: dict,
     dok_distribution: dict,
     analysis_version: str,
@@ -232,20 +233,48 @@ def save_student_learning_profile(
 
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
+    interactions = list_student_interactions(student_id, limit=None)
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
index 99729c5..4a0529c 100644
--- a/apps/api/test_learning_store.py
+++ b/apps/api/test_learning_store.py
@@ -209,20 +209,101 @@ def test_learning_profile_and_pipeline_metrics_round_trip_json(tmp_path):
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
+def test_rebuild_learning_profile_uses_complete_interaction_history(tmp_path):
+    learning_store.init_learning_store(tmp_path / "learning.sqlite3")
+    student = learning_store.upsert_student(
+        "alice", "alice.sigaa", "Alice", "student", ["CALCULO_I"]
+    )
+
+    for index in range(105):
+        learning_store.save_student_interaction(
+            student_id="alice",
+            profile_id=student["profile_id"],
+            chat_id="chat-1",
+            question=f"Question {index}",
+            answer="Answer",
+            dok_level=1 if index < 5 else 2,
+            dok_confidence=0.6,
+            theme=None,
+            subject="CALCULO_I",
+            model="test-model",
+            lumia_version="test-version",
+            trace_id=f"trace-{index}",
+            timestamp=float(index),
+        )
+
+    rebuilt = learning_store.rebuild_learning_profile(
+        "alice",
+        model="test-model",
+        lumia_version="test-version",
+    )
+
+    assert json.loads(rebuilt["dok_distribution_json"])["total"] == 105
+    assert json.loads(rebuilt["dok_distribution_json"])["counts"] == {
+        "1": 5,
+        "2": 100,
+        "3": 0,
+        "4": 0,
+    }
+
+
+def test_rebuild_learning_profile_returns_none_for_unknown_student(tmp_path):
+    learning_store.init_learning_store(tmp_path / "learning.sqlite3")
+
+    rebuilt = learning_store.rebuild_learning_profile(
+        "missing",
+        model="test-model",
+        lumia_version="test-version",
+    )
+
+    assert rebuilt is None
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
```
