# Review Package DOK Infra Task 2

## Base
f9cd76f

## Head
45564c7f9cd58e41002f7d319b3e5c475428a8c4

## Commits
45564c7 fix: enforce learning store foreign keys

## Stat
 apps/api/app/services/learning_store.py | 25 ++++++---
 apps/api/test_learning_store.py         | 96 +++++++++++++++++++++++++++++++++
 2 files changed, 113 insertions(+), 8 deletions(-)

## Diff
diff --git a/apps/api/app/services/learning_store.py b/apps/api/app/services/learning_store.py
index 5e3bc31..1a7d085 100644
--- a/apps/api/app/services/learning_store.py
+++ b/apps/api/app/services/learning_store.py
@@ -7,94 +7,101 @@ from pathlib import Path
 from app.config import LEARNING_DB_PATH
 
 
 _db_path = Path(LEARNING_DB_PATH)
 
 
 def _connect() -> sqlite3.Connection:
     _db_path.parent.mkdir(parents=True, exist_ok=True)
     connection = sqlite3.connect(_db_path)
     connection.row_factory = sqlite3.Row
+    connection.execute("PRAGMA foreign_keys = ON")
     return connection
 
 
 def _row_to_dict(row: sqlite3.Row | None) -> dict | None:
     return dict(row) if row is not None else None
 
 
 def _json(value: dict | list) -> str:
     return json.dumps(value, ensure_ascii=False)
 
 
 def init_learning_store(db_path: Path | str | None = None) -> None:
     global _db_path
     if db_path is not None:
         _db_path = Path(db_path)
     with _connect() as connection:
         connection.executescript(
             """
             CREATE TABLE IF NOT EXISTS students (
-                id INTEGER PRIMARY KEY AUTOINCREMENT,
+                profile_id TEXT PRIMARY KEY,
                 student_id TEXT NOT NULL UNIQUE,
                 sigaa_user_id TEXT NOT NULL,
-                profile_id TEXT NOT NULL UNIQUE,
                 name TEXT NOT NULL,
                 role TEXT NOT NULL,
                 subjects_json TEXT NOT NULL,
                 created_at REAL NOT NULL,
                 updated_at REAL NOT NULL
             );
             CREATE TABLE IF NOT EXISTS student_interactions (
                 id INTEGER PRIMARY KEY AUTOINCREMENT,
                 interaction_id TEXT NOT NULL UNIQUE,
                 student_id TEXT NOT NULL,
-                profile_id TEXT NOT NULL,
+                profile_id TEXT NOT NULL REFERENCES students(profile_id),
                 chat_id TEXT NOT NULL,
                 question TEXT NOT NULL,
                 answer TEXT NOT NULL,
                 dok_level INTEGER NOT NULL,
                 dok_confidence REAL NOT NULL,
                 theme TEXT,
                 subject TEXT,
                 timestamp REAL NOT NULL,
                 model TEXT,
                 lumia_version TEXT,
                 trace_id TEXT
             );
             CREATE TABLE IF NOT EXISTS student_learning_profiles (
                 id INTEGER PRIMARY KEY AUTOINCREMENT,
                 student_id TEXT NOT NULL UNIQUE,
-                profile_id TEXT NOT NULL,
+                profile_id TEXT NOT NULL UNIQUE REFERENCES students(profile_id),
                 cognitive_profile_json TEXT NOT NULL,
                 dok_distribution_json TEXT NOT NULL,
                 analysis_version TEXT NOT NULL,
                 model TEXT,
                 lumia_version TEXT,
                 created_at REAL NOT NULL,
                 updated_at REAL NOT NULL
             );
             CREATE TABLE IF NOT EXISTS pipeline_metrics (
                 id INTEGER PRIMARY KEY AUTOINCREMENT,
                 trace_id TEXT NOT NULL UNIQUE,
                 student_id TEXT NOT NULL,
                 chat_id TEXT,
                 subject TEXT,
                 pipeline_times_json TEXT NOT NULL,
                 tokens_json TEXT NOT NULL,
                 processing_times_json TEXT NOT NULL,
                 status TEXT NOT NULL,
                 model TEXT,
                 lumia_version TEXT,
+                interaction_id TEXT REFERENCES student_interactions(interaction_id),
                 created_at REAL NOT NULL
             );
             """
         )
+        columns = {
+            row["name"]
+            for row in connection.execute("PRAGMA table_info(pipeline_metrics)").fetchall()
+        }
+        if "interaction_id" not in columns:
+            connection.execute("ALTER TABLE pipeline_metrics ADD COLUMN interaction_id TEXT")
 
 
 def upsert_student(
     student_id: str,
     sigaa_user_id: str,
     name: str,
     role: str,
     subjects: list[str],
 ) -> dict:
     now = time.time()
@@ -236,35 +243,37 @@ def save_pipeline_metrics(
     trace_id: str,
     student_id: str,
     chat_id: str | None,
     subject: str | None,
     pipeline_times: dict,
     tokens: dict,
     processing_times: dict,
     status: str,
     model: str | None,
     lumia_version: str | None,
+    interaction_id: str | None = None,
 ) -> dict:
     with _connect() as connection:
         connection.execute(
             """
             INSERT INTO pipeline_metrics
                 (trace_id, student_id, chat_id, subject, pipeline_times_json, tokens_json,
-                 processing_times_json, status, model, lumia_version, created_at)
-            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
+                 processing_times_json, status, model, lumia_version, interaction_id, created_at)
+            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
             ON CONFLICT(trace_id) DO UPDATE SET
                 student_id = excluded.student_id,
                 chat_id = excluded.chat_id,
                 subject = excluded.subject,
                 pipeline_times_json = excluded.pipeline_times_json,
                 tokens_json = excluded.tokens_json,
                 processing_times_json = excluded.processing_times_json,
                 status = excluded.status,
                 model = excluded.model,
-                lumia_version = excluded.lumia_version
+                lumia_version = excluded.lumia_version,
+                interaction_id = excluded.interaction_id
             """,
             (trace_id, student_id, chat_id, subject, _json(pipeline_times), _json(tokens),
-             _json(processing_times), status, model, lumia_version, time.time()),
+             _json(processing_times), status, model, lumia_version, interaction_id, time.time()),
         )
         return _row_to_dict(
             connection.execute("SELECT * FROM pipeline_metrics WHERE trace_id = ?", (trace_id,)).fetchone()
         )
diff --git a/apps/api/test_learning_store.py b/apps/api/test_learning_store.py
index e3a0aea..99729c5 100644
--- a/apps/api/test_learning_store.py
+++ b/apps/api/test_learning_store.py
@@ -207,10 +207,106 @@ def test_learning_profile_and_pipeline_metrics_round_trip_json(tmp_path):
         "observations": ["progress"]
     }
     assert json.loads(profile["dok_distribution_json"]) == {"counts": {"1": 2, "2": 1}}
     with sqlite3.connect(db_path) as connection:
         row = connection.execute(
             "select pipeline_times_json, tokens_json, processing_times_json from pipeline_metrics"
         ).fetchone()
     assert json.loads(row[0]) == {"total": 1.2}
     assert json.loads(row[1]) == {"prompt": 10}
     assert json.loads(metrics["processing_times_json"]) == {"retrieval": 0.2}
+
+
+def test_foreign_keys_reject_orphan_interaction_and_profile(tmp_path):
+    learning_store.init_learning_store(tmp_path / "learning.sqlite3")
+
+    with pytest.raises(sqlite3.IntegrityError):
+        learning_store.save_student_interaction(
+            student_id="missing",
+            profile_id="missing-profile",
+            chat_id="chat-1",
+            question="Question",
+            answer="Answer",
+            dok_level=2,
+            dok_confidence=0.4,
+            theme=None,
+            subject="CALCULO_I",
+            model="test-model",
+            lumia_version="test-version",
+            trace_id="trace-orphan",
+        )
+
+    with pytest.raises(sqlite3.IntegrityError):
+        learning_store.save_student_learning_profile(
+            student_id="missing",
+            profile_id="missing-profile",
+            cognitive_profile={"cache": True},
+            dok_distribution={"total": 0},
+            analysis_version="cognitive_progression_v1",
+            model="test-model",
+            lumia_version="test-version",
+        )
+
+
+def test_pipeline_metrics_interaction_id_fk_is_enforced_but_nullable(tmp_path):
+    learning_store.init_learning_store(tmp_path / "learning.sqlite3")
+    student = learning_store.upsert_student(
+        "alice", "alice.sigaa", "Alice", "student", ["CALCULO_I"]
+    )
+    interaction = learning_store.save_student_interaction(
+        student_id="alice",
+        profile_id=student["profile_id"],
+        chat_id="chat-1",
+        question="Question",
+        answer="Answer",
+        dok_level=2,
+        dok_confidence=0.4,
+        theme=None,
+        subject="CALCULO_I",
+        model="test-model",
+        lumia_version="test-version",
+        trace_id="trace-1",
+    )
+
+    nullable = learning_store.save_pipeline_metrics(
+        trace_id="trace-pre-interaction",
+        student_id="alice",
+        chat_id="chat-1",
+        subject="CALCULO_I",
+        pipeline_times={"total": 0.1},
+        tokens={"total_tokens": 1},
+        processing_times={},
+        status="error",
+        model=None,
+        lumia_version="test-version",
+        interaction_id=None,
+    )
+    linked = learning_store.save_pipeline_metrics(
+        trace_id="trace-linked",
+        student_id="alice",
+        chat_id="chat-1",
+        subject="CALCULO_I",
+        pipeline_times={"total": 0.1},
+        tokens={"total_tokens": 1},
+        processing_times={},
+        status="success",
+        model="test-model",
+        lumia_version="test-version",
+        interaction_id=interaction["interaction_id"],
+    )
+
+    assert nullable["interaction_id"] is None
+    assert linked["interaction_id"] == interaction["interaction_id"]
+    with pytest.raises(sqlite3.IntegrityError):
+        learning_store.save_pipeline_metrics(
+            trace_id="trace-orphan-metric",
+            student_id="alice",
+            chat_id="chat-1",
+            subject="CALCULO_I",
+            pipeline_times={"total": 0.1},
+            tokens={"total_tokens": 1},
+            processing_times={},
+            status="success",
+            model="test-model",
+            lumia_version="test-version",
+            interaction_id="missing-interaction",
+        )
