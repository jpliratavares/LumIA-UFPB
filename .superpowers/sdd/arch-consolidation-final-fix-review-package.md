47b18a4 fix: enforce pipeline metrics learning identity
 apps/api/app/services/chat_pipeline.py     |  12 ++--
 apps/api/app/services/learning_store.py    |  48 +++++++++++--
 apps/api/test_learning_store.py            | 110 +++++++++++++++++++++++++++++
 docs/architecture/dok_learning_pipeline.md |  31 +++++---
 4 files changed, 178 insertions(+), 23 deletions(-)
diff --git a/apps/api/app/services/chat_pipeline.py b/apps/api/app/services/chat_pipeline.py
index 1a4dcbf..3ac42e5 100644
--- a/apps/api/app/services/chat_pipeline.py
+++ b/apps/api/app/services/chat_pipeline.py
@@ -152,20 +152,26 @@ async def process_chat_message(command: ChatPipelineCommand) -> dict:
     analysis = await analyze_question(command.message, subject, chat["messages"])
     dok = analysis.dok
     theme = analysis.theme
     prompt_tipo = analysis.prompt_type
     query_expandida = analysis.expanded_query
     interaction_semantics = analysis.semantics
     processing_times.update(analysis.processing_times)
     stage_statuses = dict(analysis.stage_statuses)
     classifier_metadata = dict(analysis.classifier_metadata)
 
+    try:
+        student = _get_or_create_student(command.user_id, allowed_subjects)
+    except Exception as exc:
+        logger.warning("Falha ao criar estudante para o chat: %s", exc)
+        student = None
+
     if prompt_tipo == "quick":
         hits = []
         answer_started_at = time.perf_counter()
         answer, log_msg, model_used = await answer_with_groq(
             command.message, hits, chat["messages"], quick_mode=True, subject=subject
         )
         processing_times["answer_generation"] = time.perf_counter() - answer_started_at
         logger.info("Chat: resposta quick para %s (modelo: %s)", subject, model_used)
     else:
         loop = asyncio.get_event_loop()
@@ -202,26 +208,20 @@ async def process_chat_message(command: ChatPipelineCommand) -> dict:
                 detail="Falha ao recuperar materiais da disciplina",
             ) from exc
         processing_times["retrieval"] = time.perf_counter() - retrieval_started_at
         logger.info("Chat: busca retornou %d hits para %s (query: %s)", len(hits), subject, query_expandida[:50])
         answer_started_at = time.perf_counter()
         answer, log_msg, model_used = await answer_with_groq(
             command.message, hits, chat["messages"], subject=subject
         )
         processing_times["answer_generation"] = time.perf_counter() - answer_started_at
 
-    try:
-        student = _get_or_create_student(command.user_id, allowed_subjects)
-    except Exception as exc:
-        logger.warning("Falha ao criar estudante para o chat: %s", exc)
-        student = None
-
     tokens = _estimate_pipeline_tokens(command.message, chat["messages"], hits, answer)
 
     if model_used == "GROQ_ERROR":
         _save_metrics(
             trace_id,
             command.user_id,
             student["profile_id"] if student is not None else None,
             command.chat_id,
             subject,
             started_at,
diff --git a/apps/api/app/services/learning_store.py b/apps/api/app/services/learning_store.py
index ee5698e..0bf6323 100644
--- a/apps/api/app/services/learning_store.py
+++ b/apps/api/app/services/learning_store.py
@@ -69,20 +69,21 @@ def _create_current_tables(connection: sqlite3.Connection) -> None:
             interaction_type TEXT NOT NULL CHECK (interaction_type IN ('academic', 'operational', 'legacy')),
             interaction_type_confidence REAL NOT NULL CHECK (interaction_type_confidence BETWEEN 0 AND 1),
             interaction_type_reason TEXT,
             learning_eligible INTEGER NOT NULL CHECK (learning_eligible IN (0, 1)),
             theme TEXT,
             subject TEXT,
             timestamp REAL NOT NULL,
             model TEXT,
             lumia_version TEXT,
             trace_id TEXT,
+            UNIQUE(interaction_id, profile_id, student_id),
             FOREIGN KEY(profile_id, student_id) REFERENCES students(profile_id, student_id)
         )
         """,
         """
         CREATE TABLE IF NOT EXISTS student_learning_profiles (
             id INTEGER PRIMARY KEY AUTOINCREMENT,
             student_id TEXT NOT NULL UNIQUE,
             profile_id TEXT NOT NULL UNIQUE REFERENCES students(profile_id),
             cognitive_profile_json TEXT NOT NULL,
             dok_distribution_json TEXT NOT NULL,
@@ -95,35 +96,37 @@ def _create_current_tables(connection: sqlite3.Connection) -> None:
             source_interaction_hash TEXT,
             computed_at REAL,
             FOREIGN KEY(profile_id, student_id) REFERENCES students(profile_id, student_id)
         )
         """,
         """
         CREATE TABLE IF NOT EXISTS pipeline_metrics (
             id INTEGER PRIMARY KEY AUTOINCREMENT,
             trace_id TEXT NOT NULL UNIQUE,
             student_id TEXT NOT NULL,
-            profile_id TEXT REFERENCES students(profile_id),
+            profile_id TEXT NOT NULL REFERENCES students(profile_id),
             chat_id TEXT,
             subject TEXT,
             pipeline_times_json TEXT NOT NULL,
             tokens_json TEXT NOT NULL,
             processing_times_json TEXT NOT NULL,
             stage_statuses_json TEXT NOT NULL DEFAULT '{}',
             classifier_metadata_json TEXT NOT NULL DEFAULT '{}',
             analysis_metadata_json TEXT NOT NULL DEFAULT '{}',
             status TEXT NOT NULL CHECK (status IN ('success', 'error', 'groq_error', 'persistence_error')),
             model TEXT,
             lumia_version TEXT,
             interaction_id TEXT REFERENCES student_interactions(interaction_id),
             created_at REAL NOT NULL,
-            FOREIGN KEY(profile_id, student_id) REFERENCES students(profile_id, student_id)
+            FOREIGN KEY(profile_id, student_id) REFERENCES students(profile_id, student_id),
+            FOREIGN KEY(interaction_id, profile_id, student_id)
+                REFERENCES student_interactions(interaction_id, profile_id, student_id)
         )
         """,
         """
         CREATE INDEX IF NOT EXISTS idx_student_interactions_profile_timestamp
         ON student_interactions(profile_id, timestamp)
         """,
         """
         CREATE INDEX IF NOT EXISTS idx_student_interactions_profile_type_timestamp
         ON student_interactions(profile_id, interaction_type, timestamp, id)
         """,
@@ -271,21 +274,27 @@ def _has_current_schema_structure(connection: sqlite3.Connection) -> bool:
     return (
         profile_id_column is not None
         and profile_id_column["pk"] == 1
         and all(
             columns.issubset(_table_columns(connection, table))
             for table, columns in required_columns.items()
         )
         and _column_is_not_null(connection, "student_interactions", "student_id")
         and _column_is_not_null(connection, "student_learning_profiles", "student_id")
         and _column_is_not_null(connection, "pipeline_metrics", "student_id")
+        and _column_is_not_null(connection, "pipeline_metrics", "profile_id")
         and _has_unique_index(connection, "students", ("profile_id", "student_id"))
+        and _has_unique_index(
+            connection,
+            "student_interactions",
+            ("interaction_id", "profile_id", "student_id"),
+        )
         and _has_foreign_key(
             connection, "student_interactions", "profile_id", "students", "profile_id"
         )
         and _has_composite_foreign_key(
             connection,
             "student_interactions",
             ("profile_id", "student_id"),
             "students",
             ("profile_id", "student_id"),
         )
@@ -305,20 +314,27 @@ def _has_current_schema_structure(connection: sqlite3.Connection) -> bool:
         and _has_composite_foreign_key(
             connection,
             "pipeline_metrics",
             ("profile_id", "student_id"),
             "students",
             ("profile_id", "student_id"),
         )
         and _has_foreign_key(
             connection, "pipeline_metrics", "interaction_id", "student_interactions", "interaction_id"
         )
+        and _has_composite_foreign_key(
+            connection,
+            "pipeline_metrics",
+            ("interaction_id", "profile_id", "student_id"),
+            "student_interactions",
+            ("interaction_id", "profile_id", "student_id"),
+        )
     )
 
 
 def _is_current_schema(connection: sqlite3.Connection) -> bool:
     return _has_current_schema_structure(connection) and (
         _has_index(
             connection,
             "student_interactions",
             ("profile_id", "timestamp"),
             "idx_student_interactions_profile_timestamp",
@@ -518,67 +534,85 @@ def _migrate_legacy_schema(connection: sqlite3.Connection) -> None:
                     OR students.student_id = profile.student_id
                  )
                 ORDER BY profile.rowid
                 """
             )
 
         if "pipeline_metrics" in legacy_tables:
             legacy_metrics = legacy_tables["pipeline_metrics"]
             legacy_columns = _table_columns(connection, legacy_metrics)
             profile_id = (
-                "metric.profile_id"
+                "COALESCE(metric.profile_id, student.profile_id)"
                 if "profile_id" in legacy_columns
                 else "student.profile_id"
             )
+            identity_matches = []
+            identity_consistency = []
+            if "student_id" in legacy_columns:
+                identity_matches.append(
+                    "(metric.student_id IS NOT NULL AND student.student_id = metric.student_id)"
+                )
+                identity_consistency.append(
+                    "(metric.student_id IS NULL OR student.student_id = metric.student_id)"
+                )
+            if "profile_id" in legacy_columns:
+                identity_matches.append(
+                    "(metric.profile_id IS NOT NULL AND student.profile_id = metric.profile_id)"
+                )
+                identity_consistency.append(
+                    "(metric.profile_id IS NULL OR student.profile_id = metric.profile_id)"
+                )
+            identity_match = " OR ".join(identity_matches) or "0"
+            identity_filter = " AND ".join(identity_consistency) or "1"
             stage_statuses = _sql_column_or_literal(
                 legacy_columns,
                 "stage_statuses_json",
                 "'{}'",
             )
             classifier_metadata = _sql_column_or_literal(
                 legacy_columns,
                 "classifier_metadata_json",
                 "'{}'",
             )
             analysis_metadata = _sql_column_or_literal(
                 legacy_columns,
                 "analysis_metadata_json",
                 "'{}'",
             )
             interaction_id = (
                 "CASE WHEN EXISTS ("
                 "SELECT 1 FROM student_interactions "
                 "WHERE student_interactions.interaction_id = metric.interaction_id"
+                f" AND student_interactions.profile_id = {profile_id}"
+                " AND student_interactions.student_id = student.student_id"
                 ") THEN metric.interaction_id END"
                 if "interaction_id" in legacy_columns
                 else "NULL"
             )
             connection.execute(
                 f"""
                 INSERT OR IGNORE INTO pipeline_metrics
                     (trace_id, student_id, profile_id, chat_id, subject, pipeline_times_json,
                      tokens_json, processing_times_json, stage_statuses_json,
                      classifier_metadata_json, analysis_metadata_json, status, model,
                      lumia_version, interaction_id, created_at)
                 SELECT metric.trace_id, student.student_id, {profile_id}, metric.chat_id,
                        metric.subject, metric.pipeline_times_json, metric.tokens_json,
                        metric.processing_times_json, {stage_statuses}, {classifier_metadata},
                        {analysis_metadata},
                        CASE WHEN metric.status IN ('success', 'error', 'groq_error', 'persistence_error')
                             THEN metric.status ELSE 'error' END,
                        metric.model, metric.lumia_version, {interaction_id}, metric.created_at
                 FROM {legacy_metrics} AS metric
                 JOIN students AS student
-                  ON (
-                    (metric.student_id IS NULL OR student.student_id = metric.student_id)
-                    AND ({profile_id} IS NULL OR student.profile_id = {profile_id})
-                  )
+                  ON ({identity_match})
+                 AND ({identity_filter})
                 WHERE metric.trace_id IS NOT NULL
                 ORDER BY metric.rowid
                 """
             )
 
         for legacy_table in legacy_tables.values():
             connection.execute(f"DROP TABLE {legacy_table}")
         _create_current_tables(connection)
         violations = connection.execute("PRAGMA foreign_key_check").fetchall()
         if violations:
diff --git a/apps/api/test_learning_store.py b/apps/api/test_learning_store.py
index edd018a..d765b08 100644
--- a/apps/api/test_learning_store.py
+++ b/apps/api/test_learning_store.py
@@ -744,20 +744,75 @@ def test_init_learning_store_migrates_legacy_schema_to_foreign_keys(tmp_path):
             pipeline_times={},
             tokens={},
             processing_times={},
             status="success",
             model="test-model",
             lumia_version="test-version",
             interaction_id="interaction-missing",
         )
 
 
+def test_legacy_migration_drops_unidentified_pipeline_metrics(tmp_path):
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
+            CREATE TABLE pipeline_metrics (
+                id INTEGER PRIMARY KEY AUTOINCREMENT,
+                trace_id TEXT NOT NULL UNIQUE,
+                student_id TEXT,
+                profile_id TEXT,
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
+            """
+            INSERT INTO pipeline_metrics
+                (trace_id, student_id, profile_id, chat_id, subject,
+                 pipeline_times_json, tokens_json, processing_times_json, status,
+                 model, lumia_version, interaction_id, created_at)
+            VALUES ('unidentified-metric', NULL, NULL, 'chat-1', 'CALCULO_I',
+                    '{}', '{}', '{}', 'error', NULL, 'test-version', NULL, 1.0)
+            """
+        )
+
+    learning_store.init_learning_store(db_path)
+
+    with sqlite3.connect(db_path) as connection:
+        assert connection.execute("SELECT COUNT(*) FROM pipeline_metrics").fetchone()[0] == 0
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
@@ -809,20 +864,75 @@ def test_pipeline_metrics_interaction_id_fk_is_enforced_but_nullable(tmp_path):
             pipeline_times={"total": 0.1},
             tokens={"total_tokens": 1},
             processing_times={},
             status="success",
             model="test-model",
             lumia_version="test-version",
             interaction_id="missing-interaction",
         )
 
 
+def test_pipeline_metrics_requires_profile_identity(tmp_path):
+    learning_store.init_learning_store(tmp_path / "learning.sqlite3")
+
+    with pytest.raises(sqlite3.IntegrityError):
+        learning_store.save_pipeline_metrics(
+            trace_id="trace-without-profile",
+            student_id="alice",
+            chat_id="chat-1",
+            subject="CALCULO_I",
+            pipeline_times={"total": 0.1},
+            tokens={"total_tokens": 1},
+            processing_times={},
+            status="error",
+            model=None,
+            lumia_version="test-version",
+            interaction_id=None,
+        )
+
+
+def test_pipeline_metrics_rejects_cross_profile_interaction_id(tmp_path):
+    learning_store.init_learning_store(tmp_path / "learning.sqlite3")
+    alice = learning_store.upsert_student("alice", "alice.sigaa", "Alice", "student", [])
+    bob = learning_store.upsert_student("bob", "bob.sigaa", "Bob", "student", [])
+    bob_interaction = learning_store.save_student_interaction(
+        student_id="bob",
+        profile_id=bob["profile_id"],
+        chat_id="chat-1",
+        question="Question",
+        answer="Answer",
+        dok_level=2,
+        dok_confidence=0.4,
+        theme=None,
+        subject="CALCULO_I",
+        model="test-model",
+        lumia_version="test-version",
+        trace_id="trace-bob",
+    )
+
+    with pytest.raises(sqlite3.IntegrityError):
+        learning_store.save_pipeline_metrics(
+            trace_id="trace-cross-profile",
+            student_id="alice",
+            profile_id=alice["profile_id"],
+            chat_id="chat-1",
+            subject="CALCULO_I",
+            pipeline_times={"total": 0.1},
+            tokens={"total_tokens": 1},
+            processing_times={},
+            status="success",
+            model="test-model",
+            lumia_version="test-version",
+            interaction_id=bob_interaction["interaction_id"],
+        )
+
+
 def test_learning_store_schema_v3_constraints_indexes_and_pragmas(tmp_path):
     db_path = tmp_path / "learning.sqlite3"
     learning_store.init_learning_store(db_path)
 
     with learning_store._connect() as connection:
         assert connection.execute("PRAGMA foreign_keys").fetchone()[0] == 1
         assert connection.execute("PRAGMA busy_timeout").fetchone()[0] >= 1000
         journal_mode = connection.execute("PRAGMA journal_mode").fetchone()[0].lower()
         assert journal_mode in {"wal", "delete", "truncate", "persist", "memory", "off"}
 
diff --git a/docs/architecture/dok_learning_pipeline.md b/docs/architecture/dok_learning_pipeline.md
index 7689185..8c3b20d 100644
--- a/docs/architecture/dok_learning_pipeline.md
+++ b/docs/architecture/dok_learning_pipeline.md
@@ -28,35 +28,39 @@ limits.
   `id` is the integer primary key and `student_id` is unique; together with
   `profile_id`, these identify the current profile for that student, with
   `profile_id` linked to `students.profile_id`. The row stores the cognitive
   profile JSON, DOK distribution JSON, analysis version, model, LumIA version,
   source interaction count, source interaction hash, computed time, and
   timestamps. It is a derived, rebuildable cache calculated only from academic
   and learning-eligible `student_interactions`; `student_interactions` is the
   source of truth for learning evidence.
 - `pipeline_metrics`: one row per pipeline trace. `id` is the integer primary
   key and `trace_id` is unique. `student_id`, `profile_id`, `chat_id`, and
-  `subject` link the execution to its student and chat context. The row stores
+  `subject` link the execution to its student and chat context. The pipeline
+  resolves or creates the student before writing metrics, so `profile_id` is
+  required for every metric row. The row stores
   total timing JSON, token metrics JSON, processing timing JSON,
   `stage_statuses_json`, `classifier_metadata_json`, `analysis_metadata_json`,
   request status, model, LumIA version, creation time, and nullable
   `interaction_id`. When an interaction was persisted, `interaction_id` is
-  linked by foreign key to `student_interactions.interaction_id`; it remains
-  `NULL` for failures that occur before interaction persistence.
+  linked by a composite foreign key to the matching
+  `student_interactions(interaction_id, profile_id, student_id)` tuple; it
+  remains `NULL` for failures that occur before interaction persistence.
 
 SQLite foreign keys are enabled for every connection with `PRAGMA
 foreign_keys = ON`. `students.profile_id` is the stable learning-domain parent
 key. Database-enforced foreign keys link interaction and learning-profile rows
-to that parent key, link metric rows to `students.profile_id` when the metric
-has a profile, and link a present pipeline metric `interaction_id` to the
-corresponding student interaction. Composite identity constraints prevent
-child rows from pairing a valid `profile_id` with the wrong `student_id`.
+to that parent key, link metric rows to `students.profile_id`, and link a
+present pipeline metric `interaction_id` to the corresponding student
+interaction for the same `profile_id` and `student_id`. Composite identity
+constraints prevent child rows from pairing a valid `profile_id` with the
+wrong `student_id` or attaching a metric to another student's interaction.
 
 The schema also enforces CHECK constraints for DOK level `1..4`, confidence
 `0..1`, canonical DOK sources, student roles, metric statuses, interaction
 types, learning eligibility, and non-negative source interaction counts.
 Indexes support common reads by profile/timestamp, profile/type/timestamp,
 profile metric creation time, metric interaction id, and trace id.
 
 The file-backed learning store requests `PRAGMA journal_mode = WAL` and sets a
 busy timeout for concurrent local access. When WAL is active, backups must
 include `learning.sqlite3`, `learning.sqlite3-wal`, and `learning.sqlite3-shm`
@@ -94,23 +98,23 @@ For `POST /chat/{chat_id}/message`, the pipeline proceeds as follows:
    subject index exists, retrieve relevant material, and generate an answer
    with that context.
 6. Save non-quick academic/learning-eligible questions to the existing
    `lumia_questions` ChromaDB collection used by analytics.
 7. `LearningRecordingService` ensures the student profile exists, persists the
    interaction in SQLite, and rebuilds the profile only when the interaction is
    academic and learning-eligible. Operational interactions are persisted for
    traceability but do not feed the profile or DOK distribution.
 8. `PipelineObserver` persists metrics keyed by `trace_id`, including timing,
    tokens, stage statuses, classifier metadata, analysis metadata, model,
-   LumIA version, status, `profile_id`, and `interaction_id` when available.
-   The response returns the same public shape: answer, retrieval hits when
-   applicable, model, DOK level/confidence, theme, and `trace_id`.
+   LumIA version, status, required `profile_id`, and `interaction_id` when
+   available. The response returns the same public shape: answer, retrieval
+   hits when applicable, model, DOK level/confidence, theme, and `trace_id`.
 
 For a successfully persisted interaction, the same `trace_id` is returned in
 the API response and stored in both `student_interactions` and
 `pipeline_metrics`, linking the user-visible response to its learning record
 and execution metrics.
 
 The token fields are estimates calculated locally from text length by
 `_estimate_tokens`; they are not usage values reported by the LLM provider.
 They should therefore be used for approximate observability and budgeting,
 not as authoritative billing or provider-usage data. Metrics can also record
@@ -145,20 +149,27 @@ future explanation workflows.
 
 Legacy databases are migrated forward in place. Rows without reliable DOK
 provenance are marked explicitly with `dok_source = "legacy"`,
 `dok_methodology_version = "legacy_unknown"`, `dok_prompt_version = NULL`,
 `dok_classifier_model = NULL`, and
 `dok_rationale = "legacy DOK provenance unavailable"`. Missing interaction
 semantics default to academic and learning-eligible only for compatibility with
 historical stored evidence; new chat records receive explicit semantic
 classification before persistence.
 
+Legacy pipeline metrics are migrated only when they can be tied
+unambiguously to a known student by `student_id` or `profile_id`. Metrics with
+no identity are dropped instead of being assigned to an arbitrary student.
+Legacy `interaction_id` values are retained only when the referenced
+interaction belongs to the same `profile_id` and `student_id`; otherwise the
+metric is preserved without an interaction link.
+
 ## Operational Notes
 
 - `LEARNING_DB_PATH` overrides the default SQLite path. Relative paths resolve
   from the project root.
 - `LUMIA_VERSION` defaults to `0.3.0` and is copied into interaction, profile,
   and pipeline metric records for traceability.
 - ChromaDB remains the vector and question-analytics system. RAG document
   collections are separate from the SQLite learning store, while
   `lumia_questions` continues to receive non-quick questions for analytics,
   clustering, backup, and maintenance. SQLite adds per-student learning and
