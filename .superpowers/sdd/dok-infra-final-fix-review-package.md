# Final Fix Review Package

Base: 43fe72e
Head: 6dab4214d7fe178a4c9672d92ec2f0fbcfb4c10d


## Commits

6dab421 fix: stabilize dok infrastructure correction

## Diff Stat

 .superpowers/sdd/dok-infra-final-fix-report.md |  51 +++++
 apps/api/app/routes/chat.py                    |  17 +-
 apps/api/app/services/dok_service.py           |  13 +-
 apps/api/app/services/learning_store.py        | 296 +++++++++++++++++++------
 apps/api/test_chat_learning_pipeline.py        |  36 +++
 apps/api/test_dok_service.py                   |  30 +++
 apps/api/test_learning_store.py                | 164 ++++++++++++++
 docs/architecture/dok_learning_pipeline.md     |   8 +-
 8 files changed, 534 insertions(+), 81 deletions(-)

## Diff
```diff
diff --git a/.superpowers/sdd/dok-infra-final-fix-report.md b/.superpowers/sdd/dok-infra-final-fix-report.md
new file mode 100644
index 0000000..edbec0d
--- /dev/null
+++ b/.superpowers/sdd/dok-infra-final-fix-report.md
@@ -0,0 +1,51 @@
+# DOK Infrastructure Final Fix Report
+
+## Files Changed
+
+- `apps/api/app/services/learning_store.py`
+- `apps/api/app/services/dok_service.py`
+- `apps/api/app/routes/chat.py`
+- `apps/api/test_learning_store.py`
+- `apps/api/test_dok_service.py`
+- `apps/api/test_chat_learning_pipeline.py`
+- `docs/architecture/dok_learning_pipeline.md`
+- `.superpowers/sdd/dok-infra-final-fix-report.md`
+
+## Fixes
+
+- Added transactional legacy SQLite schema rebuilding during store initialization.
+  Valid parent-linked interactions, profiles, and metrics are retained; orphan
+  child rows are excluded, and valid metric interaction links are retained.
+- Restricted fallback DOK 1 to anchored direct-recall forms without indicators
+  of explanation, comparison, evidence, justification, or other mixed work.
+- Replaced the chat route's default 100-row profile computation with
+  `rebuild_learning_profile()`, which reads the complete history.
+- Corrected the architecture documentation to describe `students.profile_id`
+  as the fresh-schema primary key.
+
+## Tests
+
+```text
+python -m pytest apps/api/test_dok_service.py apps/api/test_learning_store.py apps/api/test_cognitive_progression_service.py apps/api/test_chat_learning_pipeline.py apps/api/test_student_login_persistence.py apps/api/test_chat_persistence.py apps/api/test_analytics_categorization.py apps/api/test_llm_groq_retry.py -q
+61 passed, 5 warnings in 17.86s
+
+python -m pytest apps/api/test_learning_store.py::test_init_learning_store_migrates_legacy_schema_to_foreign_keys -q
+1 passed in 0.08s
+
+python -m compileall -q apps/api/app/services/learning_store.py apps/api/app/services/dok_service.py apps/api/app/routes/chat.py
+exit 0
+
+git diff --check -- <changed files>
+exit 0; only CRLF conversion warnings were emitted
+```
+
+## Self-Review
+
+- `init_learning_store()` rebuilds old tables only when the constrained schema
+  is absent, and the migration test initializes the migrated database twice.
+- Regression coverage verifies `PRAGMA foreign_key_list`, `PRAGMA
+  foreign_keys`, preservation of valid rows, and rejection of orphan writes.
+- DOK regressions cover all three reported mixed-task prompts while existing
+  direct-recall and extended-investigation tests remain green.
+- A live chat regression proves the persisted profile includes 106 interactions,
+  exceeding the former default 100-row window.
diff --git a/apps/api/app/routes/chat.py b/apps/api/app/routes/chat.py
index aa01d34..2574eff 100644
--- a/apps/api/app/routes/chat.py
+++ b/apps/api/app/routes/chat.py
@@ -11,31 +11,26 @@ from app.schemas import (
     MessageRequest,
     ChatResponse,
     ChatDetail,
     ChatSummary,
     MessageResponse,
     Hit,
 )
 from app.security import require_user_id, validate_path_component
 from app.config import LUMIA_VERSION
 from app.services.analytics_service import categorize_question
-from app.services.cognitive_progression_service import (
-    analyze_cognitive_progression,
-    build_dok_distribution,
-)
 from app.services.dok_service import classify_dok
 from app.services.learning_store import (
     get_student,
-    list_student_interactions,
+    rebuild_learning_profile,
     save_pipeline_metrics,
     save_student_interaction,
-    save_student_learning_profile,
     upsert_student,
 )
 from app.services.llm_service import _estimate_tokens, answer_with_groq, classify_prompt
 from app.services.questions_service import save_question
 from app.services.materials_service import list_subject_files as get_subject_files
 from app.services.rag_service import (
     ensure_store,
     search,
     get_chat,
     set_chat,
@@ -390,28 +385,22 @@ async def send_message(
             answer=answer,
             dok_level=dok.level,
             dok_confidence=dok.confidence,
             theme=theme,
             subject=subject,
             model=model_used,
             lumia_version=LUMIA_VERSION,
             trace_id=trace_id,
         )
         interaction_id = saved_interaction["interaction_id"]
-        interactions = list_student_interactions(user_id)
-        cognitive_profile = analyze_cognitive_progression(interactions)
-        save_student_learning_profile(
-            student_id=user_id,
-            profile_id=student["profile_id"],
-            cognitive_profile=cognitive_profile,
-            dok_distribution=build_dok_distribution(interactions),
-            analysis_version=cognitive_profile["analysis_version"],
+        rebuild_learning_profile(
+            user_id,
             model=model_used,
             lumia_version=LUMIA_VERSION,
         )
     except Exception as exc:
         persistence_status = "persistence_error"
         logger.warning("Falha ao persistir aprendizagem do chat: %s", exc)
     finally:
         _save_metrics(
             trace_id,
             user_id,
diff --git a/apps/api/app/services/dok_service.py b/apps/api/app/services/dok_service.py
index 593d329..0f01f02 100644
--- a/apps/api/app/services/dok_service.py
+++ b/apps/api/app/services/dok_service.py
@@ -21,32 +21,43 @@ def _normalize_text(value: str) -> str:
         char
         for char in unicodedata.normalize("NFKD", value.lower())
         if not unicodedata.combining(char)
     )
     return " ".join("".join(char if char.isalnum() else " " for char in normalized).split())
 
 
 def _heuristic_classify(question: str) -> DOKClassification:
     text = _normalize_text(question)
     direct_recall_markers = ("o que e", "o que sao", "defina", "liste", "identifique")
+    complex_task_markers = (
+        "explique", "explica", "diferenca", "compare", "comparar", "justifique",
+        "justificativa", "evidencia", "evidencias", "conclusao", "converge",
+        "metodo", "metodos", "porque", "como", "aplique", "calcule", "resolva",
+        "analise", "avalie", "relacione",
+    )
     long_horizon_markers = ("projeto", "investigacao", "ao longo", "planeje", "desenvolva")
     task_action_markers = ("crie", "desenvolva", "investigue", "planeje")
     extended_work_markers = ("semestre", "varias etapas", "comparando tres", "pesquisa", "plano")
 
     if (
         any(marker in text for marker in long_horizon_markers)
         and any(marker in text for marker in task_action_markers)
         and any(marker in text for marker in extended_work_markers)
     ):
         return DOKClassification(4, 0.6, "Pergunta de investigacao estendida claramente identificada pelo fallback.", "heuristic")
 
-    if any(marker in text for marker in direct_recall_markers):
+    words = set(text.split())
+    is_direct_recall = any(
+        text == marker or text.startswith(f"{marker} ")
+        for marker in direct_recall_markers
+    ) and not words.intersection(complex_task_markers)
+    if is_direct_recall:
         return DOKClassification(1, 0.6, "Pergunta de recordacao direta claramente identificada pelo fallback.", "heuristic")
 
     return DOKClassification(2, 0.35, "Fallback incerto; sem evidencia suficiente para um nivel mais extremo.", "heuristic")
 
 
 async def classify_dok(
     question: str,
     subject: str | None = None,
     client=None,
 ) -> DOKClassification:
diff --git a/apps/api/app/services/learning_store.py b/apps/api/app/services/learning_store.py
index 0615f16..3c2f296 100644
--- a/apps/api/app/services/learning_store.py
+++ b/apps/api/app/services/learning_store.py
@@ -1,107 +1,279 @@
 import json
 import sqlite3
 import time
 import uuid
 from pathlib import Path
 
 from app.config import LEARNING_DB_PATH
 
 
 _db_path = Path(LEARNING_DB_PATH)
+_LEARNING_TABLES = (
+    "students",
+    "student_interactions",
+    "student_learning_profiles",
+    "pipeline_metrics",
+)
 
 
 def _connect() -> sqlite3.Connection:
     _db_path.parent.mkdir(parents=True, exist_ok=True)
     connection = sqlite3.connect(_db_path)
     connection.row_factory = sqlite3.Row
     connection.execute("PRAGMA foreign_keys = ON")
     return connection
 
 
 def _row_to_dict(row: sqlite3.Row | None) -> dict | None:
     return dict(row) if row is not None else None
 
 
 def _json(value: dict | list) -> str:
     return json.dumps(value, ensure_ascii=False)
 
 
+def _create_current_tables(connection: sqlite3.Connection) -> None:
+    for statement in (
+        """
+        CREATE TABLE IF NOT EXISTS students (
+            profile_id TEXT PRIMARY KEY,
+            student_id TEXT NOT NULL UNIQUE,
+            sigaa_user_id TEXT NOT NULL,
+            name TEXT NOT NULL,
+            role TEXT NOT NULL,
+            subjects_json TEXT NOT NULL,
+            created_at REAL NOT NULL,
+            updated_at REAL NOT NULL
+        )
+        """,
+        """
+        CREATE TABLE IF NOT EXISTS student_interactions (
+            id INTEGER PRIMARY KEY AUTOINCREMENT,
+            interaction_id TEXT NOT NULL UNIQUE,
+            student_id TEXT NOT NULL,
+            profile_id TEXT NOT NULL REFERENCES students(profile_id),
+            chat_id TEXT NOT NULL,
+            question TEXT NOT NULL,
+            answer TEXT NOT NULL,
+            dok_level INTEGER NOT NULL,
+            dok_confidence REAL NOT NULL,
+            theme TEXT,
+            subject TEXT,
+            timestamp REAL NOT NULL,
+            model TEXT,
+            lumia_version TEXT,
+            trace_id TEXT
+        )
+        """,
+        """
+        CREATE TABLE IF NOT EXISTS student_learning_profiles (
+            id INTEGER PRIMARY KEY AUTOINCREMENT,
+            student_id TEXT NOT NULL UNIQUE,
+            profile_id TEXT NOT NULL UNIQUE REFERENCES students(profile_id),
+            cognitive_profile_json TEXT NOT NULL,
+            dok_distribution_json TEXT NOT NULL,
+            analysis_version TEXT NOT NULL,
+            model TEXT,
+            lumia_version TEXT,
+            created_at REAL NOT NULL,
+            updated_at REAL NOT NULL
+        )
+        """,
+        """
+        CREATE TABLE IF NOT EXISTS pipeline_metrics (
+            id INTEGER PRIMARY KEY AUTOINCREMENT,
+            trace_id TEXT NOT NULL UNIQUE,
+            student_id TEXT NOT NULL,
+            chat_id TEXT,
+            subject TEXT,
+            pipeline_times_json TEXT NOT NULL,
+            tokens_json TEXT NOT NULL,
+            processing_times_json TEXT NOT NULL,
+            status TEXT NOT NULL,
+            model TEXT,
+            lumia_version TEXT,
+            interaction_id TEXT REFERENCES student_interactions(interaction_id),
+            created_at REAL NOT NULL
+        )
+        """,
+    ):
+        connection.execute(statement)
+
+
+def _table_columns(connection: sqlite3.Connection, table: str) -> set[str]:
+    return {
+        row["name"]
+        for row in connection.execute(f"PRAGMA table_info({table})").fetchall()
+    }
+
+
+def _has_foreign_key(
+    connection: sqlite3.Connection,
+    table: str,
+    column: str,
+    parent_table: str,
+    parent_column: str,
+) -> bool:
+    return any(
+        row["from"] == column
+        and row["table"] == parent_table
+        and row["to"] == parent_column
+        for row in connection.execute(f"PRAGMA foreign_key_list({table})").fetchall()
+    )
+
+
+def _is_current_schema(connection: sqlite3.Connection) -> bool:
+    tables = {
+        row["name"]
+        for row in connection.execute(
+            "SELECT name FROM sqlite_master WHERE type = 'table'"
+        ).fetchall()
+    }
+    if not set(_LEARNING_TABLES).issubset(tables):
+        return False
+
+    student_columns = connection.execute("PRAGMA table_info(students)").fetchall()
+    profile_id_column = next(
+        (column for column in student_columns if column["name"] == "profile_id"), None
+    )
+    return (
+        profile_id_column is not None
+        and profile_id_column["pk"] == 1
+        and "interaction_id" in _table_columns(connection, "pipeline_metrics")
+        and _has_foreign_key(
+            connection, "student_interactions", "profile_id", "students", "profile_id"
+        )
+        and _has_foreign_key(
+            connection, "student_learning_profiles", "profile_id", "students", "profile_id"
+        )
+        and _has_foreign_key(
+            connection, "pipeline_metrics", "interaction_id", "student_interactions", "interaction_id"
+        )
+    )
+
+
+def _migrate_legacy_schema(connection: sqlite3.Connection) -> None:
+    existing_tables = {
+        row["name"]
+        for row in connection.execute(
+            "SELECT name FROM sqlite_master WHERE type = 'table'"
+        ).fetchall()
+        if row["name"] in _LEARNING_TABLES
+    }
+    legacy_tables = {table: f"_legacy_{table}" for table in existing_tables}
+
+    connection.execute("PRAGMA foreign_keys = OFF")
+    try:
+        connection.execute("BEGIN IMMEDIATE")
+        for table, legacy_table in legacy_tables.items():
+            connection.execute(f"ALTER TABLE {table} RENAME TO {legacy_table}")
+        _create_current_tables(connection)
+
+        if "students" in legacy_tables:
+            legacy_students = legacy_tables["students"]
+            connection.execute(
+                f"""
+                INSERT OR IGNORE INTO students
+                    (profile_id, student_id, sigaa_user_id, name, role, subjects_json,
+                     created_at, updated_at)
+                SELECT profile_id, student_id, sigaa_user_id, name, role, subjects_json,
+                       created_at, updated_at
+                FROM {legacy_students}
+                WHERE profile_id IS NOT NULL AND student_id IS NOT NULL
+                ORDER BY rowid
+                """
+            )
+
+        if "student_interactions" in legacy_tables:
+            legacy_interactions = legacy_tables["student_interactions"]
+            connection.execute(
+                f"""
+                INSERT OR IGNORE INTO student_interactions
+                    (interaction_id, student_id, profile_id, chat_id, question, answer,
+                     dok_level, dok_confidence, theme, subject, timestamp, model,
+                     lumia_version, trace_id)
+                SELECT interaction_id, interaction.student_id, interaction.profile_id,
+                       chat_id, question, answer, dok_level, dok_confidence, theme,
+                       subject, timestamp, model, lumia_version, trace_id
+                FROM {legacy_interactions} AS interaction
+                JOIN students ON students.profile_id = interaction.profile_id
+                ORDER BY interaction.rowid
+                """
+            )
+
+        if "student_learning_profiles" in legacy_tables:
+            legacy_profiles = legacy_tables["student_learning_profiles"]
+            connection.execute(
+                f"""
+                INSERT OR IGNORE INTO student_learning_profiles
+                    (student_id, profile_id, cognitive_profile_json, dok_distribution_json,
+                     analysis_version, model, lumia_version, created_at, updated_at)
+                SELECT profile.student_id, profile.profile_id, profile.cognitive_profile_json,
+                       profile.dok_distribution_json, profile.analysis_version, profile.model,
+                       profile.lumia_version, profile.created_at, profile.updated_at
+                FROM {legacy_profiles} AS profile
+                JOIN students ON students.profile_id = profile.profile_id
+                ORDER BY profile.rowid
+                """
+            )
+
+        if "pipeline_metrics" in legacy_tables:
+            legacy_metrics = legacy_tables["pipeline_metrics"]
+            legacy_columns = _table_columns(connection, legacy_metrics)
+            interaction_id = (
+                "CASE WHEN EXISTS ("
+                "SELECT 1 FROM student_interactions "
+                "WHERE student_interactions.interaction_id = metric.interaction_id"
+                ") THEN metric.interaction_id END"
+                if "interaction_id" in legacy_columns
+                else "NULL"
+            )
+            connection.execute(
+                f"""
+                INSERT OR IGNORE INTO pipeline_metrics
+                    (trace_id, student_id, chat_id, subject, pipeline_times_json,
+                     tokens_json, processing_times_json, status, model, lumia_version,
+                     interaction_id, created_at)
+                SELECT trace_id, student_id, chat_id, subject, pipeline_times_json,
+                       tokens_json, processing_times_json, status, model, lumia_version,
+                       {interaction_id}, created_at
+                FROM {legacy_metrics} AS metric
+                ORDER BY metric.rowid
+                """
+            )
+
+        for legacy_table in legacy_tables.values():
+            connection.execute(f"DROP TABLE {legacy_table}")
+        connection.execute("COMMIT")
+    except Exception:
+        connection.execute("ROLLBACK")
+        raise
+    finally:
+        connection.execute("PRAGMA foreign_keys = ON")
+
+
 def init_learning_store(db_path: Path | str | None = None) -> None:
     global _db_path
     if db_path is not None:
         _db_path = Path(db_path)
     with _connect() as connection:
-        connection.executescript(
-            """
-            CREATE TABLE IF NOT EXISTS students (
-                profile_id TEXT PRIMARY KEY,
-                student_id TEXT NOT NULL UNIQUE,
-                sigaa_user_id TEXT NOT NULL,
-                name TEXT NOT NULL,
-                role TEXT NOT NULL,
-                subjects_json TEXT NOT NULL,
-                created_at REAL NOT NULL,
-                updated_at REAL NOT NULL
-            );
-            CREATE TABLE IF NOT EXISTS student_interactions (
-                id INTEGER PRIMARY KEY AUTOINCREMENT,
-                interaction_id TEXT NOT NULL UNIQUE,
-                student_id TEXT NOT NULL,
-                profile_id TEXT NOT NULL REFERENCES students(profile_id),
-                chat_id TEXT NOT NULL,
-                question TEXT NOT NULL,
-                answer TEXT NOT NULL,
-                dok_level INTEGER NOT NULL,
-                dok_confidence REAL NOT NULL,
-                theme TEXT,
-                subject TEXT,
-                timestamp REAL NOT NULL,
-                model TEXT,
-                lumia_version TEXT,
-                trace_id TEXT
-            );
-            CREATE TABLE IF NOT EXISTS student_learning_profiles (
-                id INTEGER PRIMARY KEY AUTOINCREMENT,
-                student_id TEXT NOT NULL UNIQUE,
-                profile_id TEXT NOT NULL UNIQUE REFERENCES students(profile_id),
-                cognitive_profile_json TEXT NOT NULL,
-                dok_distribution_json TEXT NOT NULL,
-                analysis_version TEXT NOT NULL,
-                model TEXT,
-                lumia_version TEXT,
-                created_at REAL NOT NULL,
-                updated_at REAL NOT NULL
-            );
-            CREATE TABLE IF NOT EXISTS pipeline_metrics (
-                id INTEGER PRIMARY KEY AUTOINCREMENT,
-                trace_id TEXT NOT NULL UNIQUE,
-                student_id TEXT NOT NULL,
-                chat_id TEXT,
-                subject TEXT,
-                pipeline_times_json TEXT NOT NULL,
-                tokens_json TEXT NOT NULL,
-                processing_times_json TEXT NOT NULL,
-                status TEXT NOT NULL,
-                model TEXT,
-                lumia_version TEXT,
-                interaction_id TEXT REFERENCES student_interactions(interaction_id),
-                created_at REAL NOT NULL
-            );
-            """
-        )
-        columns = {
+        existing_tables = {
             row["name"]
-            for row in connection.execute("PRAGMA table_info(pipeline_metrics)").fetchall()
+            for row in connection.execute(
+                "SELECT name FROM sqlite_master WHERE type = 'table'"
+            ).fetchall()
         }
-        if "interaction_id" not in columns:
-            connection.execute("ALTER TABLE pipeline_metrics ADD COLUMN interaction_id TEXT")
+        if not set(_LEARNING_TABLES).intersection(existing_tables):
+            _create_current_tables(connection)
+        elif not _is_current_schema(connection):
+            _migrate_legacy_schema(connection)
 
 
 def upsert_student(
     student_id: str,
     sigaa_user_id: str,
     name: str,
     role: str,
     subjects: list[str],
 ) -> dict:
     now = time.time()
diff --git a/apps/api/test_chat_learning_pipeline.py b/apps/api/test_chat_learning_pipeline.py
index 122b29d..ec1237c 100644
--- a/apps/api/test_chat_learning_pipeline.py
+++ b/apps/api/test_chat_learning_pipeline.py
@@ -82,20 +82,56 @@ def test_chat_message_persists_dok_interaction_profile_and_metrics(monkeypatch,
     tokens = json.loads(row[4])
     assert tokens["question_tokens"] > 0
     assert tokens["answer_tokens"] > 0
     assert tokens["total_tokens"] > 0
     processing_times = json.loads(row[5])
     assert processing_times["dok_classification"] >= 0
     assert processing_times["prompt_classification"] >= 0
     assert processing_times["answer_generation"] >= 0
 
 
+def test_live_chat_profile_uses_complete_interaction_history(monkeypatch, tmp_path):
+    _prepare_chat(monkeypatch, tmp_path)
+    student = learning_store.get_student("alice")
+    for index in range(105):
+        learning_store.save_student_interaction(
+            student_id="alice",
+            profile_id=student["profile_id"],
+            chat_id="chat-1",
+            question=f"Question {index}",
+            answer="Answer",
+            dok_level=1,
+            dok_confidence=0.6,
+            theme=None,
+            subject="CALCULO_I",
+            model="test-model",
+            lumia_version="test-version",
+            trace_id=f"trace-{index}",
+            timestamp=float(index),
+        )
+
+    async def fake_answer(question, hits, history, quick_mode=False, subject=None):
+        return "Resposta teste", None, "test-model"
+
+    monkeypatch.setattr("app.routes.chat.answer_with_groq", fake_answer)
+
+    response = TestClient(app).post(
+        "/chat/chat-1/message",
+        headers={"X-User-Id": "alice"},
+        json={"message": "O que e derivada?"},
+    )
+
+    assert response.status_code == 200
+    profile = learning_store.get_student_learning_profile("alice")
+    assert json.loads(profile["dok_distribution_json"])["total"] == 106
+
+
 def test_chat_message_records_groq_error_metrics_and_returns_metadata(monkeypatch, tmp_path):
     db_path = _prepare_chat(monkeypatch, tmp_path, create_student=False)
 
     async def fake_answer(question, hits, history, quick_mode=False, subject=None):
         return "Servico indisponivel", "upstream failure", "GROQ_ERROR"
 
     monkeypatch.setattr("app.routes.chat.answer_with_groq", fake_answer)
 
     client = TestClient(app)
     response = client.post(
diff --git a/apps/api/test_dok_service.py b/apps/api/test_dok_service.py
index c3f6668..6433679 100644
--- a/apps/api/test_dok_service.py
+++ b/apps/api/test_dok_service.py
@@ -14,20 +14,50 @@ def test_dok_level_1_for_recall_definition(monkeypatch):
     assert result.level == 1
     assert 0.0 <= result.confidence <= 1.0
     assert result.source == "heuristic"
 
 
 def test_dok_level_2_for_explain_compare(monkeypatch):
     monkeypatch.setattr("app.services.dok_service.GROQ_API_KEY", None)
     assert classify("Explique a diferenca entre limite e derivada").level == 2
 
 
+def test_fallback_keeps_mixed_recall_and_explanation_at_dok_2(monkeypatch):
+    monkeypatch.setattr("app.services.dok_service.GROQ_API_KEY", None)
+
+    result = classify("O que explica a diferenca entre limite e derivada?")
+
+    assert result.level == 2
+    assert result.confidence <= 0.5
+    assert result.source == "heuristic"
+
+
+def test_fallback_keeps_comparison_with_identification_at_dok_2(monkeypatch):
+    monkeypatch.setattr("app.services.dok_service.GROQ_API_KEY", None)
+
+    result = classify("Compare os metodos e identifique qual converge mais rapido.")
+
+    assert result.level == 2
+    assert result.confidence <= 0.5
+    assert result.source == "heuristic"
+
+
+def test_fallback_keeps_identification_with_justification_at_dok_2(monkeypatch):
+    monkeypatch.setattr("app.services.dok_service.GROQ_API_KEY", None)
+
+    result = classify("Identifique evidencias e justifique a conclusao.")
+
+    assert result.level == 2
+    assert result.confidence <= 0.5
+    assert result.source == "heuristic"
+
+
 def test_fallback_does_not_promote_justification_keyword_to_dok_3(monkeypatch):
     monkeypatch.setattr("app.services.dok_service.GROQ_API_KEY", None)
 
     result = classify("Justifique sua resposta sobre limites.")
 
     assert result.level == 2
     assert result.confidence <= 0.5
     assert result.source == "heuristic"
 
 
diff --git a/apps/api/test_learning_store.py b/apps/api/test_learning_store.py
index 4a0529c..fddcb99 100644
--- a/apps/api/test_learning_store.py
+++ b/apps/api/test_learning_store.py
@@ -321,20 +321,184 @@ def test_foreign_keys_reject_orphan_interaction_and_profile(tmp_path):
             student_id="missing",
             profile_id="missing-profile",
             cognitive_profile={"cache": True},
             dok_distribution={"total": 0},
             analysis_version="cognitive_progression_v1",
             model="test-model",
             lumia_version="test-version",
         )
 
 
+def test_init_learning_store_migrates_legacy_schema_to_foreign_keys(tmp_path):
+    db_path = tmp_path / "learning.sqlite3"
+    with sqlite3.connect(db_path) as connection:
+        connection.executescript(
+            """
+            CREATE TABLE students (
+                id INTEGER PRIMARY KEY AUTOINCREMENT,
+                student_id TEXT NOT NULL UNIQUE,
+                sigaa_user_id TEXT NOT NULL,
+                profile_id TEXT NOT NULL UNIQUE,
+                name TEXT NOT NULL,
+                role TEXT NOT NULL,
+                subjects_json TEXT NOT NULL,
+                created_at REAL NOT NULL,
+                updated_at REAL NOT NULL
+            );
+            CREATE TABLE student_interactions (
+                id INTEGER PRIMARY KEY AUTOINCREMENT,
+                interaction_id TEXT NOT NULL UNIQUE,
+                student_id TEXT NOT NULL,
+                profile_id TEXT NOT NULL,
+                chat_id TEXT NOT NULL,
+                question TEXT NOT NULL,
+                answer TEXT NOT NULL,
+                dok_level INTEGER NOT NULL,
+                dok_confidence REAL NOT NULL,
+                theme TEXT,
+                subject TEXT,
+                timestamp REAL NOT NULL,
+                model TEXT,
+                lumia_version TEXT,
+                trace_id TEXT
+            );
+            CREATE TABLE student_learning_profiles (
+                id INTEGER PRIMARY KEY AUTOINCREMENT,
+                student_id TEXT NOT NULL UNIQUE,
+                profile_id TEXT NOT NULL,
+                cognitive_profile_json TEXT NOT NULL,
+                dok_distribution_json TEXT NOT NULL,
+                analysis_version TEXT NOT NULL,
+                model TEXT,
+                lumia_version TEXT,
+                created_at REAL NOT NULL,
+                updated_at REAL NOT NULL
+            );
+            CREATE TABLE pipeline_metrics (
+                id INTEGER PRIMARY KEY AUTOINCREMENT,
+                trace_id TEXT NOT NULL UNIQUE,
+                student_id TEXT NOT NULL,
+                chat_id TEXT,
+                subject TEXT,
+                pipeline_times_json TEXT NOT NULL,
+                tokens_json TEXT NOT NULL,
+                processing_times_json TEXT NOT NULL,
+                status TEXT NOT NULL,
+                model TEXT,
+                lumia_version TEXT,
+                interaction_id TEXT,
+                created_at REAL NOT NULL
+            );
+            """
+        )
+        connection.execute(
+            "INSERT INTO students VALUES (1, ?, ?, ?, ?, ?, ?, ?, ?)",
+            ("alice", "alice.sigaa", "profile-alice", "Alice", "student", "[]", 1.0, 1.0),
+        )
+        connection.execute(
+            "INSERT INTO student_interactions VALUES (1, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
+            ("interaction-alice", "alice", "profile-alice", "chat-1", "Question", "Answer", 2,
+             0.4, None, "CALCULO_I", 1.0, "test-model", "test-version", "trace-alice"),
+        )
+        connection.execute(
+            "INSERT INTO student_interactions VALUES (2, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
+            ("interaction-orphan", "missing", "profile-missing", "chat-1", "Question", "Answer", 2,
+             0.4, None, "CALCULO_I", 2.0, "test-model", "test-version", "trace-orphan"),
+        )
+        connection.execute(
+            "INSERT INTO student_learning_profiles VALUES (1, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
+            ("alice", "profile-alice", "{}", "{}", "v1", "test-model", "test-version", 1.0, 1.0),
+        )
+        connection.execute(
+            "INSERT INTO student_learning_profiles VALUES (2, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
+            ("missing", "profile-missing", "{}", "{}", "v1", "test-model", "test-version", 2.0, 2.0),
+        )
+        connection.execute(
+            """
+                INSERT INTO pipeline_metrics
+                    (id, trace_id, student_id, chat_id, subject, pipeline_times_json,
+                     tokens_json, processing_times_json, status, model, lumia_version,
+                     interaction_id, created_at)
+                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
+                """,
+                (1, "metric-alice", "alice", "chat-1", "CALCULO_I", "{}", "{}", "{}",
+                 "success", "test-model", "test-version", "interaction-alice", 1.0),
+            )
+
+    learning_store.init_learning_store(db_path)
+    learning_store.init_learning_store(db_path)
+
+    with sqlite3.connect(db_path) as connection:
+        interaction_foreign_keys = connection.execute(
+            "PRAGMA foreign_key_list(student_interactions)"
+        ).fetchall()
+        profile_foreign_keys = connection.execute(
+            "PRAGMA foreign_key_list(student_learning_profiles)"
+        ).fetchall()
+        metrics_foreign_keys = connection.execute(
+            "PRAGMA foreign_key_list(pipeline_metrics)"
+        ).fetchall()
+        assert ("profile_id", "students", "profile_id") in {
+            (row[3], row[2], row[4]) for row in interaction_foreign_keys
+        }
+        assert ("profile_id", "students", "profile_id") in {
+            (row[3], row[2], row[4]) for row in profile_foreign_keys
+        }
+        assert ("interaction_id", "student_interactions", "interaction_id") in {
+            (row[3], row[2], row[4]) for row in metrics_foreign_keys
+        }
+        assert connection.execute(
+            "SELECT interaction_id FROM student_interactions ORDER BY interaction_id"
+        ).fetchall() == [("interaction-alice",)]
+        assert connection.execute(
+            "SELECT student_id FROM student_learning_profiles"
+        ).fetchall() == [("alice",)]
+        assert connection.execute(
+            "SELECT trace_id, interaction_id FROM pipeline_metrics"
+        ).fetchall() == [
+            ("metric-alice", "interaction-alice")
+        ]
+
+    with learning_store._connect() as connection:
+        assert connection.execute("PRAGMA foreign_keys").fetchone()[0] == 1
+
+    with pytest.raises(sqlite3.IntegrityError):
+        learning_store.save_student_interaction(
+            student_id="missing",
+            profile_id="profile-missing",
+            chat_id="chat-1",
+            question="Question",
+            answer="Answer",
+            dok_level=2,
+            dok_confidence=0.4,
+            theme=None,
+            subject="CALCULO_I",
+            model="test-model",
+            lumia_version="test-version",
+            trace_id="trace-missing",
+        )
+    with pytest.raises(sqlite3.IntegrityError):
+        learning_store.save_pipeline_metrics(
+            trace_id="metric-orphan",
+            student_id="alice",
+            chat_id="chat-1",
+            subject="CALCULO_I",
+            pipeline_times={},
+            tokens={},
+            processing_times={},
+            status="success",
+            model="test-model",
+            lumia_version="test-version",
+            interaction_id="interaction-missing",
+        )
+
+
 def test_pipeline_metrics_interaction_id_fk_is_enforced_but_nullable(tmp_path):
     learning_store.init_learning_store(tmp_path / "learning.sqlite3")
     student = learning_store.upsert_student(
         "alice", "alice.sigaa", "Alice", "student", ["CALCULO_I"]
     )
     interaction = learning_store.save_student_interaction(
         student_id="alice",
         profile_id=student["profile_id"],
         chat_id="chat-1",
         question="Question",
diff --git a/docs/architecture/dok_learning_pipeline.md b/docs/architecture/dok_learning_pipeline.md
index d441c30..0118e19 100644
--- a/docs/architecture/dok_learning_pipeline.md
+++ b/docs/architecture/dok_learning_pipeline.md
@@ -2,24 +2,24 @@
 
 ## SQLite Persistence
 
 The learning store uses SQLite at `data/learning.sqlite3` by default. The path
 can be changed with `LEARNING_DB_PATH`. The store is initialized on API startup
 and uses JSON text columns for structured values such as subjects and analysis
 results.
 
 It contains four tables:
 
-- `students`: one row per student identity. `id` is the integer primary key;
-  `student_id` is unique; and `profile_id` is a unique, stable UUID generated
-  on first login. The row also stores the SIGAA user id, display name, role,
-  enrolled subjects, and timestamps.
+- `students`: one row per student identity. `profile_id` is the primary key
+  and a stable UUID generated on first login; `student_id` is unique. The row
+  also stores the SIGAA user id, display name, role, enrolled subjects, and
+  timestamps.
 - `student_interactions`: one row per persisted chat answer. `id` is the
   integer primary key and `interaction_id` is a unique UUID. `student_id` and
   `profile_id` identify the student, with `profile_id` linked to the parent
   `students.profile_id`. The row stores
   the question and answer, DOK level and confidence, theme, subject, model,
   LumIA version, timestamp, chat id, and pipeline `trace_id`.
 - `student_learning_profiles`: the latest cognitive summary for a student.
   `id` is the integer primary key and `student_id` is unique; together with
   `profile_id`, these identify the current profile for that student, with
   `profile_id` linked to `students.profile_id`. The row stores the cognitive
```
