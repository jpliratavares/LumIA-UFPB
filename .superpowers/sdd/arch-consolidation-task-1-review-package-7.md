# Review Package Task 1 Final Re-review 4

Base: 8255516
Head: fe48ec2bca047a704af7a180ed1575c4cb1ec7a4


## Commits

fe48ec2 fix: migrate nullable profile cache identity links
49fa4c8 fix: preserve nullable v3 identity records
cd943ce fix: migrate nullable schema v3 identity links
eaa265e fix: enforce non-null learning identity links
595155b fix: repair schema v3 indexes without legacy remigration
7f32247 fix: complete learning store schema v3 indexes
7df52d6 feat: consolidate learning store schema integrity

## Diff Stat

 apps/api/app/services/learning_store.py    | 467 ++++++++++++++++++++++---
 apps/api/test_learning_store.py            | 541 +++++++++++++++++++++++++++++
 docs/architecture/dok_learning_pipeline.md |   6 +
 3 files changed, 972 insertions(+), 42 deletions(-)

## Diff
```diff
diff --git a/apps/api/app/services/learning_store.py b/apps/api/app/services/learning_store.py
index 3c2f296..062fe77 100644
--- a/apps/api/app/services/learning_store.py
+++ b/apps/api/app/services/learning_store.py
@@ -14,151 +14,373 @@ _LEARNING_TABLES = (
     "student_learning_profiles",
     "pipeline_metrics",
 )
 
 
 def _connect() -> sqlite3.Connection:
     _db_path.parent.mkdir(parents=True, exist_ok=True)
     connection = sqlite3.connect(_db_path)
     connection.row_factory = sqlite3.Row
     connection.execute("PRAGMA foreign_keys = ON")
+    connection.execute("PRAGMA busy_timeout = 5000")
+    connection.execute("PRAGMA journal_mode = WAL")
     return connection
 
 
 def _row_to_dict(row: sqlite3.Row | None) -> dict | None:
     return dict(row) if row is not None else None
 
 
 def _json(value: dict | list) -> str:
     return json.dumps(value, ensure_ascii=False)
 
 
 def _create_current_tables(connection: sqlite3.Connection) -> None:
     for statement in (
         """
         CREATE TABLE IF NOT EXISTS students (
             profile_id TEXT PRIMARY KEY,
             student_id TEXT NOT NULL UNIQUE,
             sigaa_user_id TEXT NOT NULL,
             name TEXT NOT NULL,
-            role TEXT NOT NULL,
+            role TEXT NOT NULL CHECK (role IN ('student', 'teacher', 'admin')),
             subjects_json TEXT NOT NULL,
             created_at REAL NOT NULL,
-            updated_at REAL NOT NULL
+            updated_at REAL NOT NULL,
+            UNIQUE(profile_id, student_id)
         )
         """,
         """
         CREATE TABLE IF NOT EXISTS student_interactions (
             id INTEGER PRIMARY KEY AUTOINCREMENT,
             interaction_id TEXT NOT NULL UNIQUE,
             student_id TEXT NOT NULL,
             profile_id TEXT NOT NULL REFERENCES students(profile_id),
             chat_id TEXT NOT NULL,
             question TEXT NOT NULL,
             answer TEXT NOT NULL,
-            dok_level INTEGER NOT NULL,
-            dok_confidence REAL NOT NULL,
+            dok_level INTEGER NOT NULL CHECK (dok_level BETWEEN 1 AND 4),
+            dok_confidence REAL NOT NULL CHECK (dok_confidence BETWEEN 0 AND 1),
+            dok_source TEXT NOT NULL CHECK (dok_source IN ('groq', 'heuristic', 'legacy', 'test')),
+            dok_methodology_version TEXT NOT NULL,
+            dok_prompt_version TEXT,
+            dok_classifier_model TEXT,
+            dok_rationale TEXT NOT NULL,
+            interaction_type TEXT NOT NULL CHECK (interaction_type IN ('academic', 'operational', 'legacy')),
+            interaction_type_confidence REAL NOT NULL CHECK (interaction_type_confidence BETWEEN 0 AND 1),
+            interaction_type_reason TEXT,
+            learning_eligible INTEGER NOT NULL CHECK (learning_eligible IN (0, 1)),
             theme TEXT,
             subject TEXT,
             timestamp REAL NOT NULL,
             model TEXT,
             lumia_version TEXT,
-            trace_id TEXT
+            trace_id TEXT,
+            FOREIGN KEY(profile_id, student_id) REFERENCES students(profile_id, student_id)
         )
         """,
         """
         CREATE TABLE IF NOT EXISTS student_learning_profiles (
             id INTEGER PRIMARY KEY AUTOINCREMENT,
             student_id TEXT NOT NULL UNIQUE,
             profile_id TEXT NOT NULL UNIQUE REFERENCES students(profile_id),
             cognitive_profile_json TEXT NOT NULL,
             dok_distribution_json TEXT NOT NULL,
             analysis_version TEXT NOT NULL,
             model TEXT,
             lumia_version TEXT,
             created_at REAL NOT NULL,
-            updated_at REAL NOT NULL
+            updated_at REAL NOT NULL,
+            source_interaction_count INTEGER NOT NULL DEFAULT 0 CHECK (source_interaction_count >= 0),
+            source_interaction_hash TEXT,
+            computed_at REAL,
+            FOREIGN KEY(profile_id, student_id) REFERENCES students(profile_id, student_id)
         )
         """,
         """
         CREATE TABLE IF NOT EXISTS pipeline_metrics (
             id INTEGER PRIMARY KEY AUTOINCREMENT,
             trace_id TEXT NOT NULL UNIQUE,
             student_id TEXT NOT NULL,
+            profile_id TEXT REFERENCES students(profile_id),
             chat_id TEXT,
             subject TEXT,
             pipeline_times_json TEXT NOT NULL,
             tokens_json TEXT NOT NULL,
             processing_times_json TEXT NOT NULL,
-            status TEXT NOT NULL,
+            stage_statuses_json TEXT NOT NULL DEFAULT '{}',
+            classifier_metadata_json TEXT NOT NULL DEFAULT '{}',
+            analysis_metadata_json TEXT NOT NULL DEFAULT '{}',
+            status TEXT NOT NULL CHECK (status IN ('success', 'error', 'groq_error', 'persistence_error')),
             model TEXT,
             lumia_version TEXT,
             interaction_id TEXT REFERENCES student_interactions(interaction_id),
-            created_at REAL NOT NULL
+            created_at REAL NOT NULL,
+            FOREIGN KEY(profile_id, student_id) REFERENCES students(profile_id, student_id)
         )
         """,
+        """
+        CREATE INDEX IF NOT EXISTS idx_student_interactions_profile_timestamp
+        ON student_interactions(profile_id, timestamp)
+        """,
+        """
+        CREATE INDEX IF NOT EXISTS idx_student_interactions_profile_type_timestamp
+        ON student_interactions(profile_id, interaction_type, timestamp, id)
+        """,
+        """
+        CREATE INDEX IF NOT EXISTS idx_pipeline_metrics_profile_created_at
+        ON pipeline_metrics(profile_id, created_at)
+        """,
+        """
+        CREATE INDEX IF NOT EXISTS idx_pipeline_metrics_interaction_id
+        ON pipeline_metrics(interaction_id)
+        """,
     ):
         connection.execute(statement)
 
 
 def _table_columns(connection: sqlite3.Connection, table: str) -> set[str]:
     return {
         row["name"]
         for row in connection.execute(f"PRAGMA table_info({table})").fetchall()
     }
 
 
+def _column_is_not_null(
+    connection: sqlite3.Connection,
+    table: str,
+    column_name: str,
+) -> bool:
+    return any(
+        row["name"] == column_name and row["notnull"] == 1
+        for row in connection.execute(f"PRAGMA table_info({table})").fetchall()
+    )
+
+
+def _sql_column_or_literal(columns: set[str], column_name: str, fallback: str) -> str:
+    return column_name if column_name in columns else fallback
+
+
 def _has_foreign_key(
     connection: sqlite3.Connection,
     table: str,
     column: str,
     parent_table: str,
     parent_column: str,
 ) -> bool:
     return any(
         row["from"] == column
         and row["table"] == parent_table
         and row["to"] == parent_column
         for row in connection.execute(f"PRAGMA foreign_key_list({table})").fetchall()
     )
 
 
-def _is_current_schema(connection: sqlite3.Connection) -> bool:
+def _has_composite_foreign_key(
+    connection: sqlite3.Connection,
+    table: str,
+    columns: tuple[str, ...],
+    parent_table: str,
+    parent_columns: tuple[str, ...],
+) -> bool:
+    foreign_keys: dict[int, list[sqlite3.Row]] = {}
+    for row in connection.execute(f"PRAGMA foreign_key_list({table})").fetchall():
+        foreign_keys.setdefault(row["id"], []).append(row)
+    return any(
+        tuple(row["from"] for row in sorted(rows, key=lambda item: item["seq"])) == columns
+        and tuple(row["table"] for row in rows) == (parent_table,) * len(columns)
+        and tuple(row["to"] for row in sorted(rows, key=lambda item: item["seq"])) == parent_columns
+        for rows in foreign_keys.values()
+    )
+
+
+def _has_unique_index(
+    connection: sqlite3.Connection, table: str, columns: tuple[str, ...]
+) -> bool:
+    for index in connection.execute(f"PRAGMA index_list({table})").fetchall():
+        if not index["unique"]:
+            continue
+        index_columns = tuple(
+            row["name"]
+            for row in connection.execute(f"PRAGMA index_info({index['name']})").fetchall()
+        )
+        if index_columns == columns:
+            return True
+    return False
+
+
+def _has_index(
+    connection: sqlite3.Connection,
+    table: str,
+    columns: tuple[str, ...],
+    name: str | None = None,
+) -> bool:
+    for index in connection.execute(f"PRAGMA index_list({table})").fetchall():
+        if name is not None and index["name"] != name:
+            continue
+        index_columns = tuple(
+            row["name"]
+            for row in sorted(
+                connection.execute(f"PRAGMA index_info({index['name']})").fetchall(),
+                key=lambda row: row["seqno"],
+            )
+        )
+        if index_columns == columns:
+            return True
+    return False
+
+
+def _has_current_schema_structure(connection: sqlite3.Connection) -> bool:
     tables = {
         row["name"]
         for row in connection.execute(
             "SELECT name FROM sqlite_master WHERE type = 'table'"
         ).fetchall()
     }
     if not set(_LEARNING_TABLES).issubset(tables):
         return False
 
     student_columns = connection.execute("PRAGMA table_info(students)").fetchall()
     profile_id_column = next(
         (column for column in student_columns if column["name"] == "profile_id"), None
     )
+    required_columns = {
+        "student_interactions": {
+            "dok_source",
+            "dok_methodology_version",
+            "dok_prompt_version",
+            "dok_classifier_model",
+            "dok_rationale",
+            "interaction_type",
+            "interaction_type_confidence",
+            "interaction_type_reason",
+            "learning_eligible",
+        },
+        "student_learning_profiles": {
+            "source_interaction_count",
+            "source_interaction_hash",
+            "computed_at",
+        },
+        "pipeline_metrics": {
+            "profile_id",
+            "stage_statuses_json",
+            "classifier_metadata_json",
+            "analysis_metadata_json",
+        },
+    }
     return (
         profile_id_column is not None
         and profile_id_column["pk"] == 1
-        and "interaction_id" in _table_columns(connection, "pipeline_metrics")
+        and all(
+            columns.issubset(_table_columns(connection, table))
+            for table, columns in required_columns.items()
+        )
+        and _column_is_not_null(connection, "student_interactions", "student_id")
+        and _column_is_not_null(connection, "student_learning_profiles", "student_id")
+        and _column_is_not_null(connection, "pipeline_metrics", "student_id")
+        and _has_unique_index(connection, "students", ("profile_id", "student_id"))
         and _has_foreign_key(
             connection, "student_interactions", "profile_id", "students", "profile_id"
         )
+        and _has_composite_foreign_key(
+            connection,
+            "student_interactions",
+            ("profile_id", "student_id"),
+            "students",
+            ("profile_id", "student_id"),
+        )
         and _has_foreign_key(
             connection, "student_learning_profiles", "profile_id", "students", "profile_id"
         )
+        and _has_composite_foreign_key(
+            connection,
+            "student_learning_profiles",
+            ("profile_id", "student_id"),
+            "students",
+            ("profile_id", "student_id"),
+        )
+        and _has_foreign_key(
+            connection, "pipeline_metrics", "profile_id", "students", "profile_id"
+        )
+        and _has_composite_foreign_key(
+            connection,
+            "pipeline_metrics",
+            ("profile_id", "student_id"),
+            "students",
+            ("profile_id", "student_id"),
+        )
         and _has_foreign_key(
             connection, "pipeline_metrics", "interaction_id", "student_interactions", "interaction_id"
         )
     )
 
 
+def _is_current_schema(connection: sqlite3.Connection) -> bool:
+    return _has_current_schema_structure(connection) and (
+        _has_index(
+            connection,
+            "student_interactions",
+            ("profile_id", "timestamp"),
+            "idx_student_interactions_profile_timestamp",
+        )
+        and _has_index(
+            connection,
+            "student_interactions",
+            ("profile_id", "interaction_type", "timestamp", "id"),
+            "idx_student_interactions_profile_type_timestamp",
+        )
+        and _has_index(connection, "student_learning_profiles", ("profile_id",))
+        and _has_index(
+            connection,
+            "pipeline_metrics",
+            ("profile_id", "created_at"),
+            "idx_pipeline_metrics_profile_created_at",
+        )
+        and _has_index(
+            connection,
+            "pipeline_metrics",
+            ("interaction_id",),
+            "idx_pipeline_metrics_interaction_id",
+        )
+        and _has_index(connection, "pipeline_metrics", ("trace_id",))
+    )
+
+
+def _repair_current_schema_indexes(connection: sqlite3.Connection) -> None:
+    required_indexes = (
+        (
+            "student_interactions",
+            "idx_student_interactions_profile_timestamp",
+            ("profile_id", "timestamp"),
+        ),
+        (
+            "student_interactions",
+            "idx_student_interactions_profile_type_timestamp",
+            ("profile_id", "interaction_type", "timestamp", "id"),
+        ),
+        (
+            "pipeline_metrics",
+            "idx_pipeline_metrics_profile_created_at",
+            ("profile_id", "created_at"),
+        ),
+        (
+            "pipeline_metrics",
+            "idx_pipeline_metrics_interaction_id",
+            ("interaction_id",),
+        ),
+    )
+    for table, name, columns in required_indexes:
+        if not _has_index(connection, table, columns, name):
+            connection.execute(f"DROP INDEX IF EXISTS {name}")
+    _create_current_tables(connection)
+
+
 def _migrate_legacy_schema(connection: sqlite3.Connection) -> None:
     existing_tables = {
         row["name"]
         for row in connection.execute(
             "SELECT name FROM sqlite_master WHERE type = 'table'"
         ).fetchall()
         if row["name"] in _LEARNING_TABLES
     }
     legacy_tables = {table: f"_legacy_{table}" for table in existing_tables}
 
@@ -172,85 +394,201 @@ def _migrate_legacy_schema(connection: sqlite3.Connection) -> None:
         if "students" in legacy_tables:
             legacy_students = legacy_tables["students"]
             connection.execute(
                 f"""
                 INSERT OR IGNORE INTO students
                     (profile_id, student_id, sigaa_user_id, name, role, subjects_json,
                      created_at, updated_at)
                 SELECT profile_id, student_id, sigaa_user_id, name, role, subjects_json,
                        created_at, updated_at
                 FROM {legacy_students}
-                WHERE profile_id IS NOT NULL AND student_id IS NOT NULL
+                WHERE profile_id IS NOT NULL
+                  AND student_id IS NOT NULL
+                  AND role IN ('student', 'teacher', 'admin')
                 ORDER BY rowid
                 """
             )
 
         if "student_interactions" in legacy_tables:
             legacy_interactions = legacy_tables["student_interactions"]
+            legacy_interaction_columns = _table_columns(connection, legacy_interactions)
+            dok_source = _sql_column_or_literal(legacy_interaction_columns, "dok_source", "'legacy'")
+            dok_methodology_version = _sql_column_or_literal(
+                legacy_interaction_columns,
+                "dok_methodology_version",
+                "'legacy_unknown'",
+            )
+            dok_prompt_version = _sql_column_or_literal(
+                legacy_interaction_columns,
+                "dok_prompt_version",
+                "NULL",
+            )
+            dok_classifier_model = _sql_column_or_literal(
+                legacy_interaction_columns,
+                "dok_classifier_model",
+                "NULL",
+            )
+            dok_rationale = _sql_column_or_literal(
+                legacy_interaction_columns,
+                "dok_rationale",
+                "'legacy DOK provenance unavailable'",
+            )
+            interaction_type = _sql_column_or_literal(
+                legacy_interaction_columns,
+                "interaction_type",
+                "'legacy'",
+            )
+            interaction_type_confidence = _sql_column_or_literal(
+                legacy_interaction_columns,
+                "interaction_type_confidence",
+                "0.0",
+            )
+            interaction_type_reason = _sql_column_or_literal(
+                legacy_interaction_columns,
+                "interaction_type_reason",
+                "'legacy interaction semantics unavailable'",
+            )
+            learning_eligible = _sql_column_or_literal(
+                legacy_interaction_columns,
+                "learning_eligible",
+                "0",
+            )
             connection.execute(
                 f"""
                 INSERT OR IGNORE INTO student_interactions
                     (interaction_id, student_id, profile_id, chat_id, question, answer,
-                     dok_level, dok_confidence, theme, subject, timestamp, model,
-                     lumia_version, trace_id)
-                SELECT interaction_id, interaction.student_id, interaction.profile_id,
-                       chat_id, question, answer, dok_level, dok_confidence, theme,
-                       subject, timestamp, model, lumia_version, trace_id
+                     dok_level, dok_confidence, dok_source, dok_methodology_version,
+                     dok_prompt_version, dok_classifier_model, dok_rationale,
+                     interaction_type, interaction_type_confidence, interaction_type_reason,
+                     learning_eligible, theme, subject, timestamp, model, lumia_version,
+                     trace_id)
+                SELECT interaction_id, students.student_id, interaction.profile_id,
+                       chat_id, question, answer, dok_level, dok_confidence,
+                       {dok_source}, {dok_methodology_version}, {dok_prompt_version},
+                       {dok_classifier_model}, {dok_rationale}, {interaction_type},
+                       {interaction_type_confidence}, {interaction_type_reason},
+                       {learning_eligible},
+                       theme, subject, timestamp, model, lumia_version, trace_id
                 FROM {legacy_interactions} AS interaction
-                JOIN students ON students.profile_id = interaction.profile_id
+                JOIN students
+                  ON students.profile_id = interaction.profile_id
+                 AND (
+                    interaction.student_id IS NULL
+                    OR students.student_id = interaction.student_id
+                 )
+                WHERE dok_level BETWEEN 1 AND 4
+                  AND dok_confidence BETWEEN 0 AND 1
                 ORDER BY interaction.rowid
                 """
             )
 
         if "student_learning_profiles" in legacy_tables:
             legacy_profiles = legacy_tables["student_learning_profiles"]
+            legacy_profile_columns = _table_columns(connection, legacy_profiles)
+            source_interaction_count = _sql_column_or_literal(
+                legacy_profile_columns,
+                "source_interaction_count",
+                "0",
+            )
+            source_interaction_hash = _sql_column_or_literal(
+                legacy_profile_columns,
+                "source_interaction_hash",
+                "NULL",
+            )
+            computed_at = _sql_column_or_literal(
+                legacy_profile_columns,
+                "computed_at",
+                "profile.updated_at",
+            )
             connection.execute(
                 f"""
                 INSERT OR IGNORE INTO student_learning_profiles
                     (student_id, profile_id, cognitive_profile_json, dok_distribution_json,
-                     analysis_version, model, lumia_version, created_at, updated_at)
-                SELECT profile.student_id, profile.profile_id, profile.cognitive_profile_json,
+                     analysis_version, model, lumia_version, created_at, updated_at,
+                     source_interaction_count, source_interaction_hash, computed_at)
+                SELECT students.student_id, profile.profile_id, profile.cognitive_profile_json,
                        profile.dok_distribution_json, profile.analysis_version, profile.model,
-                       profile.lumia_version, profile.created_at, profile.updated_at
+                       profile.lumia_version, profile.created_at, profile.updated_at,
+                       {source_interaction_count}, {source_interaction_hash}, {computed_at}
                 FROM {legacy_profiles} AS profile
-                JOIN students ON students.profile_id = profile.profile_id
+                JOIN students
+                  ON students.profile_id = profile.profile_id
+                 AND (
+                    profile.student_id IS NULL
+                    OR students.student_id = profile.student_id
+                 )
                 ORDER BY profile.rowid
                 """
             )
 
         if "pipeline_metrics" in legacy_tables:
             legacy_metrics = legacy_tables["pipeline_metrics"]
             legacy_columns = _table_columns(connection, legacy_metrics)
+            profile_id = (
+                "metric.profile_id"
+                if "profile_id" in legacy_columns
+                else "student.profile_id"
+            )
+            stage_statuses = _sql_column_or_literal(
+                legacy_columns,
+                "stage_statuses_json",
+                "'{}'",
+            )
+            classifier_metadata = _sql_column_or_literal(
+                legacy_columns,
+                "classifier_metadata_json",
+                "'{}'",
+            )
+            analysis_metadata = _sql_column_or_literal(
+                legacy_columns,
+                "analysis_metadata_json",
+                "'{}'",
+            )
             interaction_id = (
                 "CASE WHEN EXISTS ("
                 "SELECT 1 FROM student_interactions "
                 "WHERE student_interactions.interaction_id = metric.interaction_id"
                 ") THEN metric.interaction_id END"
                 if "interaction_id" in legacy_columns
                 else "NULL"
             )
             connection.execute(
                 f"""
                 INSERT OR IGNORE INTO pipeline_metrics
-                    (trace_id, student_id, chat_id, subject, pipeline_times_json,
-                     tokens_json, processing_times_json, status, model, lumia_version,
-                     interaction_id, created_at)
-                SELECT trace_id, student_id, chat_id, subject, pipeline_times_json,
-                       tokens_json, processing_times_json, status, model, lumia_version,
-                       {interaction_id}, created_at
+                    (trace_id, student_id, profile_id, chat_id, subject, pipeline_times_json,
+                     tokens_json, processing_times_json, stage_statuses_json,
+                     classifier_metadata_json, analysis_metadata_json, status, model,
+                     lumia_version, interaction_id, created_at)
+                SELECT metric.trace_id, student.student_id, {profile_id}, metric.chat_id,
+                       metric.subject, metric.pipeline_times_json, metric.tokens_json,
+                       metric.processing_times_json, {stage_statuses}, {classifier_metadata},
+                       {analysis_metadata},
+                       CASE WHEN metric.status IN ('success', 'error', 'groq_error', 'persistence_error')
+                            THEN metric.status ELSE 'error' END,
+                       metric.model, metric.lumia_version, {interaction_id}, metric.created_at
                 FROM {legacy_metrics} AS metric
+                JOIN students AS student
+                  ON (
+                    (metric.student_id IS NULL OR student.student_id = metric.student_id)
+                    AND ({profile_id} IS NULL OR student.profile_id = {profile_id})
+                  )
+                WHERE metric.trace_id IS NOT NULL
                 ORDER BY metric.rowid
                 """
             )
 
         for legacy_table in legacy_tables.values():
             connection.execute(f"DROP TABLE {legacy_table}")
+        _create_current_tables(connection)
+        violations = connection.execute("PRAGMA foreign_key_check").fetchall()
+        if violations:
+            raise sqlite3.IntegrityError(f"foreign key violations after migration: {violations}")
         connection.execute("COMMIT")
     except Exception:
         connection.execute("ROLLBACK")
         raise
     finally:
         connection.execute("PRAGMA foreign_keys = ON")
 
 
 def init_learning_store(db_path: Path | str | None = None) -> None:
     global _db_path
@@ -259,21 +597,24 @@ def init_learning_store(db_path: Path | str | None = None) -> None:
     with _connect() as connection:
         existing_tables = {
             row["name"]
             for row in connection.execute(
                 "SELECT name FROM sqlite_master WHERE type = 'table'"
             ).fetchall()
         }
         if not set(_LEARNING_TABLES).intersection(existing_tables):
             _create_current_tables(connection)
         elif not _is_current_schema(connection):
-            _migrate_legacy_schema(connection)
+            if _has_current_schema_structure(connection):
+                _repair_current_schema_indexes(connection)
+            else:
+                _migrate_legacy_schema(connection)
 
 
 def upsert_student(
     student_id: str,
     sigaa_user_id: str,
     name: str,
     role: str,
     subjects: list[str],
 ) -> dict:
     now = time.time()
@@ -316,37 +657,52 @@ def save_student_interaction(
     question: str,
     answer: str,
     dok_level: int,
     dok_confidence: float,
     theme: str | None,
     subject: str | None,
     model: str | None,
     lumia_version: str | None,
     trace_id: str | None,
     timestamp: float | None = None,
+    dok_source: str = "legacy",
+    dok_methodology_version: str = "legacy_unknown",
+    dok_prompt_version: str | None = None,
+    dok_classifier_model: str | None = None,
+    dok_rationale: str = "legacy DOK provenance unavailable",
+    interaction_type: str = "legacy",
+    interaction_type_confidence: float = 0.0,
+    interaction_type_reason: str | None = "legacy interaction semantics unavailable",
+    learning_eligible: int = 0,
 ) -> dict:
     if type(dok_level) is not int or dok_level not in {1, 2, 3, 4}:
         raise ValueError("dok_level must be between 1 and 4")
     confidence = max(0.0, min(1.0, float(dok_confidence)))
     interaction_id = str(uuid.uuid4())
     with _connect() as connection:
         connection.execute(
             """
             INSERT INTO student_interactions
                 (interaction_id, student_id, profile_id, chat_id, question, answer,
-                 dok_level, dok_confidence, theme, subject, timestamp, model,
-                 lumia_version, trace_id)
-            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
+                  dok_level, dok_confidence, dok_source, dok_methodology_version,
+                  dok_prompt_version, dok_classifier_model, dok_rationale,
+                  interaction_type, interaction_type_confidence, interaction_type_reason,
+                  learning_eligible, theme, subject, timestamp, model, lumia_version,
+                  trace_id)
+            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
             """,
             (interaction_id, student_id, profile_id, chat_id, question, answer, dok_level,
-             confidence, theme, subject, timestamp if timestamp is not None else time.time(),
-             model, lumia_version, trace_id),
+             confidence, dok_source, dok_methodology_version, dok_prompt_version,
+             dok_classifier_model, dok_rationale, interaction_type,
+             interaction_type_confidence, interaction_type_reason, learning_eligible, theme,
+             subject, timestamp if timestamp is not None else time.time(), model,
+             lumia_version, trace_id),
         )
         return _row_to_dict(
             connection.execute(
                 "SELECT * FROM student_interactions WHERE interaction_id = ?", (interaction_id,)
             ).fetchone()
         )
 
 
 def list_student_interactions(student_id: str, limit: int | None = 100) -> list[dict]:
     effective_limit = -1 if limit is None else max(0, limit)
@@ -368,40 +724,48 @@ def list_student_interactions(student_id: str, limit: int | None = 100) -> list[
 
 
 def save_student_learning_profile(
     student_id: str,
     profile_id: str,
     cognitive_profile: dict,
     dok_distribution: dict,
     analysis_version: str,
     model: str | None,
     lumia_version: str | None,
+    source_interaction_count: int = 0,
+    source_interaction_hash: str | None = None,
+    computed_at: float | None = None,
 ) -> dict:
     now = time.time()
     with _connect() as connection:
         connection.execute(
             """
             INSERT INTO student_learning_profiles
                 (student_id, profile_id, cognitive_profile_json, dok_distribution_json,
-                 analysis_version, model, lumia_version, created_at, updated_at)
-            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
+                  analysis_version, model, lumia_version, created_at, updated_at,
+                  source_interaction_count, source_interaction_hash, computed_at)
+            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
             ON CONFLICT(student_id) DO UPDATE SET
                 profile_id = excluded.profile_id,
                 cognitive_profile_json = excluded.cognitive_profile_json,
                 dok_distribution_json = excluded.dok_distribution_json,
                 analysis_version = excluded.analysis_version,
                 model = excluded.model,
                 lumia_version = excluded.lumia_version,
-                updated_at = excluded.updated_at
+                updated_at = excluded.updated_at,
+                source_interaction_count = excluded.source_interaction_count,
+                source_interaction_hash = excluded.source_interaction_hash,
+                computed_at = excluded.computed_at
             """,
             (student_id, profile_id, _json(cognitive_profile), _json(dok_distribution),
-             analysis_version, model, lumia_version, now, now),
+             analysis_version, model, lumia_version, now, now, source_interaction_count,
+             source_interaction_hash, computed_at if computed_at is not None else now),
         )
         return _row_to_dict(
             connection.execute(
                 "SELECT * FROM student_learning_profiles WHERE student_id = ?", (student_id,)
             ).fetchone()
         )
 
 
 def get_student_learning_profile(student_id: str) -> dict | None:
     with _connect() as connection:
@@ -430,51 +794,70 @@ def rebuild_learning_profile(
     cognitive_profile = analyze_cognitive_progression(interactions)
     dok_distribution = build_dok_distribution(interactions)
     return save_student_learning_profile(
         student_id=student_id,
         profile_id=student["profile_id"],
         cognitive_profile=cognitive_profile,
         dok_distribution=dok_distribution,
         analysis_version=cognitive_profile["analysis_version"],
         model=model,
         lumia_version=lumia_version,
+        source_interaction_count=len(interactions),
+        computed_at=time.time(),
     )
 
 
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
     lumia_version: str | None,
     interaction_id: str | None = None,
+    profile_id: str | None = None,
+    stage_statuses: dict | None = None,
+    classifier_metadata: dict | None = None,
+    analysis_metadata: dict | None = None,
 ) -> dict:
     with _connect() as connection:
+        if profile_id is None and student_id is not None:
+            student = connection.execute(
+                "SELECT profile_id FROM students WHERE student_id = ?", (student_id,)
+            ).fetchone()
+            profile_id = student["profile_id"] if student is not None else None
         connection.execute(
             """
             INSERT INTO pipeline_metrics
-                (trace_id, student_id, chat_id, subject, pipeline_times_json, tokens_json,
-                 processing_times_json, status, model, lumia_version, interaction_id, created_at)
-            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
+                (trace_id, student_id, profile_id, chat_id, subject, pipeline_times_json,
+                 tokens_json, processing_times_json, stage_statuses_json,
+                 classifier_metadata_json, analysis_metadata_json, status, model,
+                 lumia_version, interaction_id, created_at)
+            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
             ON CONFLICT(trace_id) DO UPDATE SET
                 student_id = excluded.student_id,
+                profile_id = excluded.profile_id,
                 chat_id = excluded.chat_id,
                 subject = excluded.subject,
                 pipeline_times_json = excluded.pipeline_times_json,
                 tokens_json = excluded.tokens_json,
                 processing_times_json = excluded.processing_times_json,
+                stage_statuses_json = excluded.stage_statuses_json,
+                classifier_metadata_json = excluded.classifier_metadata_json,
+                analysis_metadata_json = excluded.analysis_metadata_json,
                 status = excluded.status,
                 model = excluded.model,
                 lumia_version = excluded.lumia_version,
                 interaction_id = excluded.interaction_id
             """,
-            (trace_id, student_id, chat_id, subject, _json(pipeline_times), _json(tokens),
-             _json(processing_times), status, model, lumia_version, interaction_id, time.time()),
+            (trace_id, student_id, profile_id, chat_id, subject, _json(pipeline_times),
+             _json(tokens), _json(processing_times), _json(stage_statuses or {}),
+             _json(classifier_metadata or {}), _json(analysis_metadata or {}), status, model,
+             lumia_version, interaction_id, time.time()),
         )
         return _row_to_dict(
             connection.execute("SELECT * FROM pipeline_metrics WHERE trace_id = ?", (trace_id,)).fetchone()
         )
diff --git a/apps/api/test_learning_store.py b/apps/api/test_learning_store.py
index fddcb99..bd29434 100644
--- a/apps/api/test_learning_store.py
+++ b/apps/api/test_learning_store.py
@@ -548,10 +548,551 @@ def test_pipeline_metrics_interaction_id_fk_is_enforced_but_nullable(tmp_path):
             chat_id="chat-1",
             subject="CALCULO_I",
             pipeline_times={"total": 0.1},
             tokens={"total_tokens": 1},
             processing_times={},
             status="success",
             model="test-model",
             lumia_version="test-version",
             interaction_id="missing-interaction",
         )
+
+
+def test_learning_store_schema_v3_constraints_indexes_and_pragmas(tmp_path):
+    db_path = tmp_path / "learning.sqlite3"
+    learning_store.init_learning_store(db_path)
+
+    with learning_store._connect() as connection:
+        assert connection.execute("PRAGMA foreign_keys").fetchone()[0] == 1
+        assert connection.execute("PRAGMA busy_timeout").fetchone()[0] >= 1000
+        journal_mode = connection.execute("PRAGMA journal_mode").fetchone()[0].lower()
+        assert journal_mode in {"wal", "delete", "truncate", "persist", "memory", "off"}
+
+        interaction_columns = {
+            row[1] for row in connection.execute("PRAGMA table_info(student_interactions)")
+        }
+        assert {
+            "dok_source",
+            "dok_methodology_version",
+            "dok_prompt_version",
+            "dok_classifier_model",
+            "dok_rationale",
+            "interaction_type",
+            "interaction_type_confidence",
+            "interaction_type_reason",
+            "learning_eligible",
+        }.issubset(interaction_columns)
+
+        profile_columns = {
+            row[1] for row in connection.execute("PRAGMA table_info(student_learning_profiles)")
+        }
+        assert {
+            "source_interaction_count",
+            "source_interaction_hash",
+            "computed_at",
+        }.issubset(profile_columns)
+
+        metric_columns = {
+            row[1] for row in connection.execute("PRAGMA table_info(pipeline_metrics)")
+        }
+        assert {
+            "profile_id",
+            "stage_statuses_json",
+            "classifier_metadata_json",
+            "analysis_metadata_json",
+        }.issubset(metric_columns)
+
+        expected_named_indexes = {
+            "student_interactions": {
+                "idx_student_interactions_profile_timestamp": ("profile_id", "timestamp"),
+                "idx_student_interactions_profile_type_timestamp": (
+                    "profile_id",
+                    "interaction_type",
+                    "timestamp",
+                    "id",
+                ),
+            },
+            "pipeline_metrics": {
+                "idx_pipeline_metrics_profile_created_at": ("profile_id", "created_at"),
+                "idx_pipeline_metrics_interaction_id": ("interaction_id",),
+            },
+        }
+        for table, expected_indexes in expected_named_indexes.items():
+            index_columns = {
+                row["name"]: tuple(
+                    column["name"]
+                    for column in connection.execute(
+                        f"PRAGMA index_info({row['name']})"
+                    ).fetchall()
+                )
+                for row in connection.execute(f"PRAGMA index_list({table})").fetchall()
+            }
+            for index_name, columns in expected_indexes.items():
+                assert index_columns[index_name] == columns
+
+        def has_index(table, columns):
+            return any(
+                tuple(
+                    column["name"]
+                    for column in connection.execute(
+                        f"PRAGMA index_info({row['name']})"
+                    ).fetchall()
+                )
+                == columns
+                for row in connection.execute(f"PRAGMA index_list({table})").fetchall()
+            )
+
+        assert has_index("student_learning_profiles", ("profile_id",))
+        assert has_index("pipeline_metrics", ("trace_id",))
+        assert learning_store._is_current_schema(connection)
+
+        connection.execute("DROP INDEX idx_pipeline_metrics_profile_created_at")
+        connection.execute(
+            "CREATE INDEX idx_pipeline_metrics_profile_created_at "
+            "ON pipeline_metrics(created_at, profile_id)"
+        )
+        assert not learning_store._is_current_schema(connection)
+
+    learning_store.init_learning_store(db_path)
+    with learning_store._connect() as connection:
+        migrated_index_columns = tuple(
+            row["name"]
+            for row in connection.execute(
+                "PRAGMA index_info(idx_pipeline_metrics_profile_created_at)"
+            ).fetchall()
+        )
+        assert migrated_index_columns == ("profile_id", "created_at")
+        assert learning_store._is_current_schema(connection)
+
+
+def test_init_learning_store_repairs_missing_v3_index_without_remigrating_data(tmp_path):
+    db_path = tmp_path / "learning.sqlite3"
+    learning_store.init_learning_store(db_path)
+    student = learning_store.upsert_student(
+        "alice", "alice.sigaa", "Alice", "student", ["CALCULO_I"]
+    )
+    interaction = learning_store.save_student_interaction(
+        student_id="alice",
+        profile_id=student["profile_id"],
+        chat_id="chat-1",
+        question="Question",
+        answer="Answer",
+        dok_level=3,
+        dok_confidence=0.91,
+        theme="integrals",
+        subject="CALCULO_I",
+        model="test-model",
+        lumia_version="test-version",
+        trace_id="trace-1",
+        dok_source="groq",
+        dok_methodology_version="dok-v4",
+        dok_prompt_version="prompt-v2",
+        dok_classifier_model="classifier-v1",
+        dok_rationale="Applied DOK analysis",
+        interaction_type="academic",
+        interaction_type_confidence=0.94,
+        interaction_type_reason="Curriculum question",
+        learning_eligible=1,
+    )
+    learning_store.save_student_learning_profile(
+        student_id="alice",
+        profile_id=student["profile_id"],
+        cognitive_profile={"level": "progressing"},
+        dok_distribution={"3": 1},
+        analysis_version="cognitive-v2",
+        model="test-model",
+        lumia_version="test-version",
+        source_interaction_count=1,
+        source_interaction_hash="interaction-hash",
+        computed_at=1234.5,
+    )
+
+    with learning_store._connect() as connection:
+        connection.execute("DROP INDEX idx_student_interactions_profile_type_timestamp")
+
+    learning_store.init_learning_store(db_path)
+
+    with learning_store._connect() as connection:
+        preserved_interaction = connection.execute(
+            """
+            SELECT dok_source, dok_methodology_version, dok_prompt_version,
+                   dok_classifier_model, dok_rationale, interaction_type,
+                   interaction_type_confidence, interaction_type_reason, learning_eligible
+            FROM student_interactions
+            WHERE interaction_id = ?
+            """,
+            (interaction["interaction_id"],),
+        ).fetchone()
+        assert dict(preserved_interaction) == {
+            "dok_source": "groq",
+            "dok_methodology_version": "dok-v4",
+            "dok_prompt_version": "prompt-v2",
+            "dok_classifier_model": "classifier-v1",
+            "dok_rationale": "Applied DOK analysis",
+            "interaction_type": "academic",
+            "interaction_type_confidence": 0.94,
+            "interaction_type_reason": "Curriculum question",
+            "learning_eligible": 1,
+        }
+        preserved_profile = connection.execute(
+            """
+            SELECT source_interaction_count, source_interaction_hash, computed_at
+            FROM student_learning_profiles
+            WHERE student_id = 'alice'
+            """
+        ).fetchone()
+        assert tuple(preserved_profile) == (1, "interaction-hash", 1234.5)
+        assert learning_store._has_index(
+            connection,
+            "student_interactions",
+            ("profile_id", "interaction_type", "timestamp", "id"),
+            "idx_student_interactions_profile_type_timestamp",
+        )
+
+
+def test_init_learning_store_upgrades_nullable_v3_identity_links_without_losing_metadata(tmp_path):
+    db_path = tmp_path / "learning.sqlite3"
+    learning_store.init_learning_store(db_path)
+    student = learning_store.upsert_student(
+        "alice", "alice.sigaa", "Alice", "student", ["CALCULO_I"]
+    )
+    interaction = learning_store.save_student_interaction(
+        student_id="alice",
+        profile_id=student["profile_id"],
+        chat_id="chat-1",
+        question="Question",
+        answer="Answer",
+        dok_level=3,
+        dok_confidence=0.91,
+        theme="integrals",
+        subject="CALCULO_I",
+        model="test-model",
+        lumia_version="test-version",
+        trace_id="trace-1",
+        dok_source="groq",
+        dok_methodology_version="dok-v4",
+        dok_prompt_version="prompt-v2",
+        dok_classifier_model="classifier-v1",
+        dok_rationale="Applied DOK analysis",
+        interaction_type="academic",
+        interaction_type_confidence=0.94,
+        interaction_type_reason="Curriculum question",
+        learning_eligible=1,
+    )
+    learning_store.save_student_learning_profile(
+        student_id="alice",
+        profile_id=student["profile_id"],
+        cognitive_profile={"level": "progressing"},
+        dok_distribution={"3": 1},
+        analysis_version="cognitive-v2",
+        model="test-model",
+        lumia_version="test-version",
+        source_interaction_count=1,
+        source_interaction_hash="interaction-hash",
+        computed_at=1234.5,
+    )
+    learning_store.save_pipeline_metrics(
+        trace_id="trace-1",
+        student_id="alice",
+        profile_id=student["profile_id"],
+        chat_id="chat-1",
+        subject="CALCULO_I",
+        pipeline_times={"total": 1},
+        tokens={"total_tokens": 1},
+        processing_times={},
+        status="success",
+        model="test-model",
+        lumia_version="test-version",
+        interaction_id=interaction["interaction_id"],
+        stage_statuses={"dok": "success"},
+        classifier_metadata={"dok_source": "groq"},
+        analysis_metadata={"profile": "rebuilt"},
+    )
+
+    with learning_store._connect() as connection:
+        connection.execute("PRAGMA foreign_keys = OFF")
+        connection.execute("ALTER TABLE student_interactions RENAME TO student_interactions_strict")
+        connection.execute(
+            """
+            CREATE TABLE student_interactions (
+                id INTEGER PRIMARY KEY AUTOINCREMENT,
+                interaction_id TEXT NOT NULL UNIQUE,
+                student_id TEXT,
+                profile_id TEXT NOT NULL REFERENCES students(profile_id),
+                chat_id TEXT NOT NULL,
+                question TEXT NOT NULL,
+                answer TEXT NOT NULL,
+                dok_level INTEGER NOT NULL CHECK (dok_level BETWEEN 1 AND 4),
+                dok_confidence REAL NOT NULL CHECK (dok_confidence BETWEEN 0 AND 1),
+                dok_source TEXT NOT NULL CHECK (dok_source IN ('groq', 'heuristic', 'legacy', 'test')),
+                dok_methodology_version TEXT NOT NULL,
+                dok_prompt_version TEXT,
+                dok_classifier_model TEXT,
+                dok_rationale TEXT NOT NULL,
+                interaction_type TEXT NOT NULL CHECK (interaction_type IN ('academic', 'operational', 'legacy')),
+                interaction_type_confidence REAL NOT NULL CHECK (interaction_type_confidence BETWEEN 0 AND 1),
+                interaction_type_reason TEXT,
+                learning_eligible INTEGER NOT NULL CHECK (learning_eligible IN (0, 1)),
+                theme TEXT,
+                subject TEXT,
+                timestamp REAL NOT NULL,
+                model TEXT,
+                lumia_version TEXT,
+                trace_id TEXT,
+                FOREIGN KEY(profile_id, student_id) REFERENCES students(profile_id, student_id)
+            )
+            """
+        )
+        connection.execute(
+            "INSERT INTO student_interactions SELECT * FROM student_interactions_strict"
+        )
+        connection.execute("UPDATE student_interactions SET student_id = NULL")
+        connection.execute("DROP TABLE student_interactions_strict")
+        connection.execute("ALTER TABLE pipeline_metrics RENAME TO pipeline_metrics_strict")
+        connection.execute(
+            """
+            CREATE TABLE pipeline_metrics (
+                id INTEGER PRIMARY KEY AUTOINCREMENT,
+                trace_id TEXT NOT NULL UNIQUE,
+                student_id TEXT,
+                profile_id TEXT REFERENCES students(profile_id),
+                chat_id TEXT,
+                subject TEXT,
+                pipeline_times_json TEXT NOT NULL,
+                tokens_json TEXT NOT NULL,
+                processing_times_json TEXT NOT NULL,
+                stage_statuses_json TEXT NOT NULL DEFAULT '{}',
+                classifier_metadata_json TEXT NOT NULL DEFAULT '{}',
+                analysis_metadata_json TEXT NOT NULL DEFAULT '{}',
+                status TEXT NOT NULL CHECK (status IN ('success', 'error', 'groq_error', 'persistence_error')),
+                model TEXT,
+                lumia_version TEXT,
+                interaction_id TEXT REFERENCES student_interactions(interaction_id),
+                created_at REAL NOT NULL,
+                FOREIGN KEY(profile_id, student_id) REFERENCES students(profile_id, student_id)
+            )
+            """
+        )
+        connection.execute("INSERT INTO pipeline_metrics SELECT * FROM pipeline_metrics_strict")
+        connection.execute("UPDATE pipeline_metrics SET student_id = NULL")
+        connection.execute("DROP TABLE pipeline_metrics_strict")
+        learning_store._repair_current_schema_indexes(connection)
+        connection.execute("PRAGMA foreign_keys = ON")
+        connection.execute("PRAGMA foreign_keys = OFF")
+        connection.execute("ALTER TABLE student_learning_profiles RENAME TO student_learning_profiles_strict")
+        connection.execute(
+            """
+            CREATE TABLE student_learning_profiles (
+                id INTEGER PRIMARY KEY AUTOINCREMENT,
+                student_id TEXT UNIQUE,
+                profile_id TEXT NOT NULL UNIQUE REFERENCES students(profile_id),
+                cognitive_profile_json TEXT NOT NULL,
+                dok_distribution_json TEXT NOT NULL,
+                analysis_version TEXT NOT NULL,
+                model TEXT,
+                lumia_version TEXT,
+                created_at REAL NOT NULL,
+                updated_at REAL NOT NULL,
+                source_interaction_count INTEGER NOT NULL DEFAULT 0 CHECK (source_interaction_count >= 0),
+                source_interaction_hash TEXT,
+                computed_at REAL,
+                FOREIGN KEY(profile_id, student_id) REFERENCES students(profile_id, student_id)
+            )
+            """
+        )
+        connection.execute(
+            "INSERT INTO student_learning_profiles SELECT * FROM student_learning_profiles_strict"
+        )
+        connection.execute("UPDATE student_learning_profiles SET student_id = NULL")
+        connection.execute("DROP TABLE student_learning_profiles_strict")
+        learning_store._repair_current_schema_indexes(connection)
+        connection.execute("PRAGMA foreign_keys = ON")
+
+    learning_store.init_learning_store(db_path)
+
+    with learning_store._connect() as connection:
+        interaction_student_id = next(
+            row for row in connection.execute("PRAGMA table_info(student_interactions)")
+            if row["name"] == "student_id"
+        )
+        metrics_student_id = next(
+            row for row in connection.execute("PRAGMA table_info(pipeline_metrics)")
+            if row["name"] == "student_id"
+        )
+        profile_student_id = next(
+            row for row in connection.execute("PRAGMA table_info(student_learning_profiles)")
+            if row["name"] == "student_id"
+        )
+        assert interaction_student_id["notnull"] == 1
+        assert metrics_student_id["notnull"] == 1
+        assert profile_student_id["notnull"] == 1
+        preserved_interaction = connection.execute(
+            """
+            SELECT dok_source, dok_methodology_version, dok_prompt_version,
+                   dok_classifier_model, dok_rationale, interaction_type,
+                   interaction_type_confidence, interaction_type_reason, learning_eligible
+            FROM student_interactions
+            WHERE interaction_id = ?
+            """,
+            (interaction["interaction_id"],),
+        ).fetchone()
+        assert dict(preserved_interaction) == {
+            "dok_source": "groq",
+            "dok_methodology_version": "dok-v4",
+            "dok_prompt_version": "prompt-v2",
+            "dok_classifier_model": "classifier-v1",
+            "dok_rationale": "Applied DOK analysis",
+            "interaction_type": "academic",
+            "interaction_type_confidence": 0.94,
+            "interaction_type_reason": "Curriculum question",
+            "learning_eligible": 1,
+        }
+        preserved_profile = connection.execute(
+            """
+            SELECT student_id, source_interaction_count, source_interaction_hash, computed_at
+            FROM student_learning_profiles
+            WHERE profile_id = ?
+            """
+            ,
+            (student["profile_id"],),
+        ).fetchone()
+        assert tuple(preserved_profile) == ("alice", 1, "interaction-hash", 1234.5)
+        metric_metadata = connection.execute(
+            """
+            SELECT stage_statuses_json, classifier_metadata_json, analysis_metadata_json
+            FROM pipeline_metrics
+            WHERE trace_id = 'trace-1'
+            """
+        ).fetchone()
+        assert json.loads(metric_metadata["stage_statuses_json"]) == {"dok": "success"}
+        assert json.loads(metric_metadata["classifier_metadata_json"]) == {"dok_source": "groq"}
+        assert json.loads(metric_metadata["analysis_metadata_json"]) == {"profile": "rebuilt"}
+
+
+def test_connect_attempts_wal_journal_mode(tmp_path, monkeypatch):
+    db_path = tmp_path / "learning.sqlite3"
+    executed_statements = []
+    real_connect = sqlite3.connect
+
+    class RecordingConnection:
+        def __init__(self, connection):
+            object.__setattr__(self, "_connection", connection)
+
+        def __getattr__(self, name):
+            return getattr(self._connection, name)
+
+        def __setattr__(self, name, value):
+            setattr(self._connection, name, value)
+
+        def execute(self, statement, *args, **kwargs):
+            executed_statements.append(statement)
+            return self._connection.execute(statement, *args, **kwargs)
+
+    def recording_connect(*args, **kwargs):
+        return RecordingConnection(real_connect(*args, **kwargs))
+
+    monkeypatch.setattr(learning_store, "_db_path", db_path)
+    monkeypatch.setattr(learning_store.sqlite3, "connect", recording_connect)
+
+    connection = learning_store._connect()
+    try:
+        journal_mode = connection.execute("PRAGMA journal_mode").fetchone()[0].lower()
+    finally:
+        connection.close()
+
+    assert "PRAGMA journal_mode = WAL" in executed_statements
+    assert journal_mode in {"wal", "delete", "truncate", "persist", "memory", "off"}
+
+
+def test_learning_store_rejects_invalid_dok_confidence_type_and_status_direct_sql(tmp_path):
+    learning_store.init_learning_store(tmp_path / "learning.sqlite3")
+    student = learning_store.upsert_student(
+        "alice", "alice.sigaa", "Alice", "student", ["CALCULO_I"]
+    )
+
+    with learning_store._connect() as connection:
+        with pytest.raises(sqlite3.IntegrityError):
+            connection.execute(
+                """
+                INSERT INTO student_interactions
+                    (interaction_id, student_id, profile_id, chat_id, question, answer, dok_level,
+                     dok_confidence, dok_source, dok_methodology_version, dok_rationale,
+                     interaction_type, interaction_type_confidence, learning_eligible, timestamp)
+                VALUES ('i1', 'alice', ?, 'chat', 'q', 'a', 5, 0.5, 'heuristic', 'v', 'r',
+                        'academic', 1.0, 1, 1.0)
+                """,
+                (student["profile_id"],),
+            )
+        with pytest.raises(sqlite3.IntegrityError):
+            connection.execute(
+                """
+                INSERT INTO student_interactions
+                    (interaction_id, student_id, profile_id, chat_id, question, answer, dok_level,
+                     dok_confidence, dok_source, dok_methodology_version, dok_rationale,
+                     interaction_type, interaction_type_confidence, learning_eligible, timestamp)
+                VALUES ('i2', 'alice', ?, 'chat', 'q', 'a', 2, 1.5, 'heuristic', 'v', 'r',
+                        'academic', 1.0, 1, 1.0)
+                """,
+                (student["profile_id"],),
+            )
+        with pytest.raises(sqlite3.IntegrityError):
+            connection.execute(
+                """
+                INSERT INTO pipeline_metrics
+                    (trace_id, student_id, profile_id, pipeline_times_json, tokens_json,
+                     processing_times_json, status, created_at)
+                VALUES ('t1', 'alice', ?, '{}', '{}', '{}', 'unknown', 1.0)
+                """,
+                (student["profile_id"],),
+            )
+
+
+def test_learning_store_rejects_profile_user_mismatch_when_student_id_is_present(tmp_path):
+    learning_store.init_learning_store(tmp_path / "learning.sqlite3")
+    alice = learning_store.upsert_student("alice", "alice.sigaa", "Alice", "student", [])
+    learning_store.upsert_student("bob", "bob.sigaa", "Bob", "student", [])
+
+    with pytest.raises(sqlite3.IntegrityError):
+        learning_store.save_student_interaction(
+            student_id="bob",
+            profile_id=alice["profile_id"],
+            chat_id="chat-1",
+            question="Question",
+            answer="Answer",
+            dok_level=2,
+            dok_confidence=0.4,
+            theme=None,
+            subject="CALCULO_I",
+            model="test-model",
+            lumia_version="test-version",
+            trace_id="trace-1",
+        )
+
+
+def test_learning_store_rejects_null_student_id_identity_bypass_direct_sql(tmp_path):
+    learning_store.init_learning_store(tmp_path / "learning.sqlite3")
+    student = learning_store.upsert_student("alice", "alice.sigaa", "Alice", "student", [])
+
+    with learning_store._connect() as connection:
+        with pytest.raises(sqlite3.IntegrityError):
+            connection.execute(
+                """
+                INSERT INTO student_interactions
+                    (interaction_id, student_id, profile_id, chat_id, question, answer,
+                     dok_level, dok_confidence, dok_source, dok_methodology_version,
+                     dok_rationale, interaction_type, interaction_type_confidence,
+                     learning_eligible, timestamp)
+                VALUES ('null-student-interaction', NULL, ?, 'chat', 'q', 'a',
+                        2, 0.5, 'heuristic', 'v', 'r', 'academic', 1.0, 1, 1.0)
+                """,
+                (student["profile_id"],),
+            )
+        with pytest.raises(sqlite3.IntegrityError):
+            connection.execute(
+                """
+                INSERT INTO pipeline_metrics
+                    (trace_id, student_id, profile_id, pipeline_times_json,
+                     tokens_json, processing_times_json, status, created_at)
+                VALUES ('null-student-metric', NULL, ?, '{}', '{}', '{}', 'success', 1.0)
+                """,
+                (student["profile_id"],),
+            )
diff --git a/docs/architecture/dok_learning_pipeline.md b/docs/architecture/dok_learning_pipeline.md
index 0118e19..616fa80 100644
--- a/docs/architecture/dok_learning_pipeline.md
+++ b/docs/architecture/dok_learning_pipeline.md
@@ -35,20 +35,26 @@ It contains four tables:
   `interaction_id`. When an interaction was persisted, `interaction_id` is
   linked by foreign key to `student_interactions.interaction_id`; it remains
   `NULL` for failures that occur before interaction persistence.
 
 SQLite foreign keys are enabled for every connection with `PRAGMA
 foreign_keys = ON`. `students.profile_id` is the stable learning-domain parent
 key. Database-enforced foreign keys link interaction and learning-profile rows
 to that parent key, and link a present pipeline metric `interaction_id` to the
 corresponding student interaction.
 
+The file-backed learning store requests `PRAGMA journal_mode = WAL` and sets a
+busy timeout for concurrent local access. When WAL is active, backups must
+include `learning.sqlite3`, `learning.sqlite3-wal`, and `learning.sqlite3-shm`
+as a consistent set. SQLite may use a different journal mode when WAL is not
+available; in that case, back up the database according to that active mode.
+
 ## SIGAA Login
 
 After SIGAA credentials are validated and courses are extracted, the login
 service creates or updates the local student record. First login generates a
 UUID `profile_id`; subsequent upserts for the same `student_id` preserve that
 value while refreshing the SIGAA id, name, role, and subjects. The login also
 creates normalized subject directories, writes `_enrolled.json`, invalidates
 the user's RAG caches, and returns `profile_id` in the login response.
 
 ## Chat Pipeline
```
