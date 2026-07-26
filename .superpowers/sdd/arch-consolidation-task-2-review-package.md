# Review Package Task 2

Base: fe48ec2
Head: ae0068c98c73156ab984efd78b1b4e084d8be4b1


## Commits

ae0068c feat: add profile scoped learning identity helpers

## Diff Stat

 apps/api/app/services/learning_store.py | 70 +++++++++++++++++++++++++++------
 apps/api/test_learning_store.py         | 58 +++++++++++++++++++++++++++
 2 files changed, 116 insertions(+), 12 deletions(-)

## Diff
```diff
diff --git a/apps/api/app/services/learning_store.py b/apps/api/app/services/learning_store.py
index 062fe77..baa0c2e 100644
--- a/apps/api/app/services/learning_store.py
+++ b/apps/api/app/services/learning_store.py
@@ -636,27 +636,56 @@ def upsert_student(
                 subjects_json = excluded.subjects_json,
                 updated_at = excluded.updated_at
             """,
             (student_id, sigaa_user_id, profile_id, name, role, _json(subjects), now, now),
         )
         return _row_to_dict(
             connection.execute("SELECT * FROM students WHERE student_id = ?", (student_id,)).fetchone()
         )
 
 
-def get_student(student_id: str) -> dict | None:
+def get_student_by_user_id(user_id: str) -> dict | None:
     with _connect() as connection:
         return _row_to_dict(
-            connection.execute("SELECT * FROM students WHERE student_id = ?", (student_id,)).fetchone()
+            connection.execute("SELECT * FROM students WHERE student_id = ?", (user_id,)).fetchone()
+        )
+
+
+def get_student_by_profile_id(profile_id: str) -> dict | None:
+    with _connect() as connection:
+        return _row_to_dict(
+            connection.execute("SELECT * FROM students WHERE profile_id = ?", (profile_id,)).fetchone()
         )
 
 
+def resolve_profile_id(user_id: str) -> str | None:
+    student = get_student_by_user_id(user_id)
+    return student["profile_id"] if student is not None else None
+
+
+def ensure_student_for_user(user_id: str, subjects: list[str]) -> dict:
+    student = get_student_by_user_id(user_id)
+    if student is not None:
+        return student
+    return upsert_student(
+        student_id=user_id,
+        sigaa_user_id=user_id,
+        name=user_id,
+        role="student",
+        subjects=subjects,
+    )
+
+
+def get_student(student_id: str) -> dict | None:
+    return get_student_by_user_id(student_id)
+
+
 def save_student_interaction(
     student_id: str,
     profile_id: str,
     chat_id: str,
     question: str,
     answer: str,
     dok_level: int,
     dok_confidence: float,
     theme: str | None,
     subject: str | None,
@@ -697,39 +726,48 @@ def save_student_interaction(
              subject, timestamp if timestamp is not None else time.time(), model,
              lumia_version, trace_id),
         )
         return _row_to_dict(
             connection.execute(
                 "SELECT * FROM student_interactions WHERE interaction_id = ?", (interaction_id,)
             ).fetchone()
         )
 
 
-def list_student_interactions(student_id: str, limit: int | None = 100) -> list[dict]:
+def list_student_interactions_by_profile_id(
+    profile_id: str, limit: int | None = 100
+) -> list[dict]:
     effective_limit = -1 if limit is None else max(0, limit)
     with _connect() as connection:
         rows = connection.execute(
             """
             SELECT * FROM (
                 SELECT *
                 FROM student_interactions
-                WHERE student_id = ?
+                WHERE profile_id = ?
                 ORDER BY timestamp DESC
                 LIMIT ?
             )
             ORDER BY timestamp ASC
             """,
-            (student_id, effective_limit),
+            (profile_id, effective_limit),
         ).fetchall()
         return [dict(row) for row in rows]
 
 
+def list_student_interactions(student_id: str, limit: int | None = 100) -> list[dict]:
+    profile_id = resolve_profile_id(student_id)
+    if profile_id is None:
+        return []
+    return list_student_interactions_by_profile_id(profile_id, limit=limit)
+
+
 def save_student_learning_profile(
     student_id: str,
     profile_id: str,
     cognitive_profile: dict,
     dok_distribution: dict,
     analysis_version: str,
     model: str | None,
     lumia_version: str | None,
     source_interaction_count: int = 0,
     source_interaction_hash: str | None = None,
@@ -760,49 +798,57 @@ def save_student_learning_profile(
              analysis_version, model, lumia_version, now, now, source_interaction_count,
              source_interaction_hash, computed_at if computed_at is not None else now),
         )
         return _row_to_dict(
             connection.execute(
                 "SELECT * FROM student_learning_profiles WHERE student_id = ?", (student_id,)
             ).fetchone()
         )
 
 
-def get_student_learning_profile(student_id: str) -> dict | None:
+def get_student_learning_profile_by_profile_id(profile_id: str) -> dict | None:
     with _connect() as connection:
         return _row_to_dict(
             connection.execute(
-                "SELECT * FROM student_learning_profiles WHERE student_id = ?", (student_id,)
+                "SELECT * FROM student_learning_profiles WHERE profile_id = ?", (profile_id,)
             ).fetchone()
         )
 
 
+def get_student_learning_profile(student_id: str) -> dict | None:
+    profile_id = resolve_profile_id(student_id)
+    if profile_id is None:
+        return None
+    return get_student_learning_profile_by_profile_id(profile_id)
+
+
 def rebuild_learning_profile(
     student_id: str,
     model: str | None,
     lumia_version: str | None,
 ) -> dict | None:
     from app.services.cognitive_progression_service import (
         analyze_cognitive_progression,
         build_dok_distribution,
     )
 
-    student = get_student(student_id)
-    if student is None:
+    profile_id = resolve_profile_id(student_id)
+    if profile_id is None:
         return None
 
-    interactions = list_student_interactions(student_id, limit=None)
+    student = get_student_by_profile_id(profile_id)
+    interactions = list_student_interactions_by_profile_id(profile_id, limit=None)
     cognitive_profile = analyze_cognitive_progression(interactions)
     dok_distribution = build_dok_distribution(interactions)
     return save_student_learning_profile(
-        student_id=student_id,
-        profile_id=student["profile_id"],
+        student_id=student["student_id"],
+        profile_id=profile_id,
         cognitive_profile=cognitive_profile,
         dok_distribution=dok_distribution,
         analysis_version=cognitive_profile["analysis_version"],
         model=model,
         lumia_version=lumia_version,
         source_interaction_count=len(interactions),
         computed_at=time.time(),
     )
 
 
diff --git a/apps/api/test_learning_store.py b/apps/api/test_learning_store.py
index bd29434..80cbbb4 100644
--- a/apps/api/test_learning_store.py
+++ b/apps/api/test_learning_store.py
@@ -44,20 +44,78 @@ def test_upsert_student_generates_and_reuses_profile_id(tmp_path):
         name="Alice Silva",
         role="student",
         subjects=["CALCULO_I", "FISICA_I"],
     )
 
     assert first["profile_id"] == second["profile_id"]
     assert second["name"] == "Alice Silva"
     assert json.loads(second["subjects_json"]) == ["CALCULO_I", "FISICA_I"]
 
 
+def test_profile_identity_helpers_resolve_user_boundary_and_profile_reads(tmp_path):
+    learning_store.init_learning_store(tmp_path / "learning.sqlite3")
+    student = learning_store.upsert_student(
+        "alice", "alice.sigaa", "Alice", "student", ["CALCULO_I"]
+    )
+
+    assert learning_store.resolve_profile_id("alice") == student["profile_id"]
+    assert learning_store.resolve_profile_id("missing") is None
+    assert learning_store.get_student_by_user_id("alice")["profile_id"] == student["profile_id"]
+    assert (
+        learning_store.get_student_by_profile_id(student["profile_id"])["student_id"] == "alice"
+    )
+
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
+    interactions = learning_store.list_student_interactions_by_profile_id(student["profile_id"])
+    assert len(interactions) == 1
+    assert interactions[0]["profile_id"] == student["profile_id"]
+
+
+def test_profile_identity_helpers_create_students_and_read_profile_cache(tmp_path):
+    learning_store.init_learning_store(tmp_path / "learning.sqlite3")
+
+    first = learning_store.ensure_student_for_user("alice", ["CALCULO_I"])
+    second = learning_store.ensure_student_for_user("alice", ["FISICA_I"])
+    profile = learning_store.save_student_learning_profile(
+        student_id="alice",
+        profile_id=first["profile_id"],
+        cognitive_profile={"observations": []},
+        dok_distribution={"total": 0},
+        analysis_version="cognitive_progression_v1",
+        model="test-model",
+        lumia_version="test-version",
+    )
+
+    assert first["profile_id"] == second["profile_id"]
+    assert first["sigaa_user_id"] == "alice"
+    assert first["name"] == "alice"
+    assert first["role"] == "student"
+    assert (
+        learning_store.get_student_learning_profile_by_profile_id(first["profile_id"])
+        == profile
+    )
+
+
 def test_student_interaction_round_trips_and_orders_by_timestamp(tmp_path):
     learning_store.init_learning_store(tmp_path / "learning.sqlite3")
     student = learning_store.upsert_student(
         "alice", "alice.sigaa", "Alice", "student", ["CALCULO_I"]
     )
 
     first = learning_store.save_student_interaction(
         student_id="alice",
         profile_id=student["profile_id"],
         chat_id="chat-1",
```
