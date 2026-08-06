import hashlib
import json
import sqlite3
import time
import uuid
from pathlib import Path

from app.config import LEARNING_DB_PATH


_db_path = Path(LEARNING_DB_PATH)
_LEARNING_TABLES = (
    "students",
    "student_interactions",
    "student_learning_profiles",
    "pipeline_metrics",
    "pedagogical_report_cache",
)


def _connect() -> sqlite3.Connection:
    _db_path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(_db_path)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA busy_timeout = 5000")
    connection.execute("PRAGMA journal_mode = WAL")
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
            role TEXT NOT NULL CHECK (role IN ('student', 'teacher', 'admin')),
            subjects_json TEXT NOT NULL,
            created_at REAL NOT NULL,
            updated_at REAL NOT NULL,
            UNIQUE(profile_id, student_id)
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
            dok_level INTEGER NOT NULL CHECK (dok_level BETWEEN 1 AND 4),
            dok_confidence REAL NOT NULL CHECK (dok_confidence BETWEEN 0 AND 1),
            dok_source TEXT NOT NULL CHECK (dok_source IN ('groq', 'heuristic', 'legacy', 'test')),
            dok_methodology_version TEXT NOT NULL,
            dok_prompt_version TEXT,
            dok_classifier_model TEXT,
            dok_rationale TEXT NOT NULL,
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
            UNIQUE(interaction_id, profile_id, student_id),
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
            analysis_version TEXT NOT NULL,
            model TEXT,
            lumia_version TEXT,
            created_at REAL NOT NULL,
            updated_at REAL NOT NULL,
            source_interaction_count INTEGER NOT NULL DEFAULT 0 CHECK (source_interaction_count >= 0),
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
            profile_id TEXT NOT NULL REFERENCES students(profile_id),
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
            FOREIGN KEY(profile_id, student_id) REFERENCES students(profile_id, student_id),
            FOREIGN KEY(interaction_id, profile_id, student_id)
                REFERENCES student_interactions(interaction_id, profile_id, student_id)
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS pedagogical_report_cache (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            report_id TEXT NOT NULL UNIQUE,
            profile_id TEXT NOT NULL REFERENCES students(profile_id),
            student_id TEXT NOT NULL,
            subject_key TEXT NOT NULL,
            display_name TEXT NOT NULL,
            period_start REAL,
            period_end REAL,
            analytics_version TEXT NOT NULL,
            source_interaction_count INTEGER NOT NULL CHECK (source_interaction_count >= 0),
            source_interaction_hash TEXT NOT NULL,
            report_json TEXT NOT NULL,
            summary_text TEXT,
            summary_model TEXT,
            summary_prompt_version TEXT,
            summary_prompt_hash TEXT,
            trace_id TEXT,
            status TEXT NOT NULL CHECK (status IN ('success', 'llm_error', 'error')),
            error_message TEXT,
            generated_at REAL NOT NULL,
            FOREIGN KEY(profile_id, student_id) REFERENCES students(profile_id, student_id),
            UNIQUE(profile_id, subject_key, period_start, period_end, analytics_version, source_interaction_hash)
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
        """
        CREATE INDEX IF NOT EXISTS idx_pipeline_metrics_profile_created_at
        ON pipeline_metrics(profile_id, created_at)
        """,
        """
        CREATE INDEX IF NOT EXISTS idx_pipeline_metrics_interaction_id
        ON pipeline_metrics(interaction_id)
        """,
        """
        CREATE INDEX IF NOT EXISTS idx_pedagogical_report_profile_subject
        ON pedagogical_report_cache(profile_id, subject_key, generated_at)
        """,
        """
        CREATE INDEX IF NOT EXISTS idx_pedagogical_report_subject_generated
        ON pedagogical_report_cache(subject_key, generated_at)
        """,
        """
        CREATE UNIQUE INDEX IF NOT EXISTS idx_pedagogical_report_null_periods
        ON pedagogical_report_cache(
            profile_id, subject_key, analytics_version, source_interaction_hash
        )
        WHERE period_start IS NULL AND period_end IS NULL
        """,
        """
        CREATE UNIQUE INDEX IF NOT EXISTS idx_pedagogical_report_null_period_start
        ON pedagogical_report_cache(
            profile_id, subject_key, period_end, analytics_version, source_interaction_hash
        )
        WHERE period_start IS NULL AND period_end IS NOT NULL
        """,
        """
        CREATE UNIQUE INDEX IF NOT EXISTS idx_pedagogical_report_null_period_end
        ON pedagogical_report_cache(
            profile_id, subject_key, period_start, analytics_version, source_interaction_hash
        )
        WHERE period_start IS NOT NULL AND period_end IS NULL
        """,
    ):
        connection.execute(statement)


def _table_columns(connection: sqlite3.Connection, table: str) -> set[str]:
    return {
        row["name"]
        for row in connection.execute(f"PRAGMA table_info({table})").fetchall()
    }


def _column_is_not_null(
    connection: sqlite3.Connection,
    table: str,
    column_name: str,
) -> bool:
    return any(
        row["name"] == column_name and row["notnull"] == 1
        for row in connection.execute(f"PRAGMA table_info({table})").fetchall()
    )


def _sql_column_or_literal(columns: set[str], column_name: str, fallback: str) -> str:
    return column_name if column_name in columns else fallback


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


def _has_composite_foreign_key(
    connection: sqlite3.Connection,
    table: str,
    columns: tuple[str, ...],
    parent_table: str,
    parent_columns: tuple[str, ...],
) -> bool:
    foreign_keys: dict[int, list[sqlite3.Row]] = {}
    for row in connection.execute(f"PRAGMA foreign_key_list({table})").fetchall():
        foreign_keys.setdefault(row["id"], []).append(row)
    return any(
        tuple(row["from"] for row in sorted(rows, key=lambda item: item["seq"])) == columns
        and tuple(row["table"] for row in rows) == (parent_table,) * len(columns)
        and tuple(row["to"] for row in sorted(rows, key=lambda item: item["seq"])) == parent_columns
        for rows in foreign_keys.values()
    )


def _has_unique_index(
    connection: sqlite3.Connection, table: str, columns: tuple[str, ...]
) -> bool:
    for index in connection.execute(f"PRAGMA index_list({table})").fetchall():
        if not index["unique"]:
            continue
        index_columns = tuple(
            row["name"]
            for row in connection.execute(f"PRAGMA index_info({index['name']})").fetchall()
        )
        if index_columns == columns:
            return True
    return False


def _has_index(
    connection: sqlite3.Connection,
    table: str,
    columns: tuple[str, ...],
    name: str | None = None,
) -> bool:
    for index in connection.execute(f"PRAGMA index_list({table})").fetchall():
        if name is not None and index["name"] != name:
            continue
        index_columns = tuple(
            row["name"]
            for row in sorted(
                connection.execute(f"PRAGMA index_info({index['name']})").fetchall(),
                key=lambda row: row["seqno"],
            )
        )
        if index_columns == columns:
            return True
    return False


def _has_null_safe_pedagogical_report_indexes(connection: sqlite3.Connection) -> bool:
    expected_indexes = (
        (
            "idx_pedagogical_report_null_periods",
            ("profile_id", "subject_key", "analytics_version", "source_interaction_hash"),
        ),
        (
            "idx_pedagogical_report_null_period_start",
            ("profile_id", "subject_key", "period_end", "analytics_version", "source_interaction_hash"),
        ),
        (
            "idx_pedagogical_report_null_period_end",
            ("profile_id", "subject_key", "period_start", "analytics_version", "source_interaction_hash"),
        ),
    )
    return all(
        _has_index(connection, "pedagogical_report_cache", columns, name)
        and any(
            row["name"] == name and row["unique"]
            for row in connection.execute(
                "PRAGMA index_list(pedagogical_report_cache)"
            ).fetchall()
        )
        for name, columns in expected_indexes
    )


def _has_current_schema_structure(connection: sqlite3.Connection) -> bool:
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
    required_columns = {
        "student_interactions": {
            "dok_source",
            "dok_methodology_version",
            "dok_prompt_version",
            "dok_classifier_model",
            "dok_rationale",
            "interaction_type",
            "interaction_type_confidence",
            "interaction_type_reason",
            "learning_eligible",
        },
        "student_learning_profiles": {
            "source_interaction_count",
            "source_interaction_hash",
            "computed_at",
        },
        "pipeline_metrics": {
            "profile_id",
            "stage_statuses_json",
            "classifier_metadata_json",
            "analysis_metadata_json",
        },
        "pedagogical_report_cache": {
            "report_id",
            "profile_id",
            "student_id",
            "subject_key",
            "display_name",
            "period_start",
            "period_end",
            "analytics_version",
            "source_interaction_count",
            "source_interaction_hash",
            "report_json",
            "summary_text",
            "summary_model",
            "summary_prompt_version",
            "summary_prompt_hash",
            "trace_id",
            "status",
            "error_message",
            "generated_at",
        },
    }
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
        and _column_is_not_null(connection, "pipeline_metrics", "profile_id")
        and _column_is_not_null(connection, "pedagogical_report_cache", "profile_id")
        and _column_is_not_null(connection, "pedagogical_report_cache", "student_id")
        and _has_unique_index(connection, "students", ("profile_id", "student_id"))
        and _has_unique_index(
            connection,
            "student_interactions",
            ("interaction_id", "profile_id", "student_id"),
        )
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
        and _has_foreign_key(
            connection, "student_learning_profiles", "profile_id", "students", "profile_id"
        )
        and _has_composite_foreign_key(
            connection,
            "student_learning_profiles",
            ("profile_id", "student_id"),
            "students",
            ("profile_id", "student_id"),
        )
        and _has_foreign_key(
            connection, "pipeline_metrics", "profile_id", "students", "profile_id"
        )
        and _has_composite_foreign_key(
            connection,
            "pipeline_metrics",
            ("profile_id", "student_id"),
            "students",
            ("profile_id", "student_id"),
        )
        and _has_foreign_key(
            connection, "pedagogical_report_cache", "profile_id", "students", "profile_id"
        )
        and _has_composite_foreign_key(
            connection,
            "pedagogical_report_cache",
            ("profile_id", "student_id"),
            "students",
            ("profile_id", "student_id"),
        )
        and _has_unique_index(
            connection,
            "pedagogical_report_cache",
            (
                "profile_id",
                "subject_key",
                "period_start",
                "period_end",
                "analytics_version",
                "source_interaction_hash",
            ),
        )
        and _has_foreign_key(
            connection, "pipeline_metrics", "interaction_id", "student_interactions", "interaction_id"
        )
        and _has_composite_foreign_key(
            connection,
            "pipeline_metrics",
            ("interaction_id", "profile_id", "student_id"),
            "student_interactions",
            ("interaction_id", "profile_id", "student_id"),
        )
    )


def _is_current_schema(connection: sqlite3.Connection) -> bool:
    return _has_current_schema_structure(connection) and (
        _has_null_safe_pedagogical_report_indexes(connection)
        and _has_index(
            connection,
            "student_interactions",
            ("profile_id", "timestamp"),
            "idx_student_interactions_profile_timestamp",
        )
        and _has_index(
            connection,
            "student_interactions",
            ("profile_id", "interaction_type", "timestamp", "id"),
            "idx_student_interactions_profile_type_timestamp",
        )
        and _has_index(connection, "student_learning_profiles", ("profile_id",))
        and _has_index(
            connection,
            "pipeline_metrics",
            ("profile_id", "created_at"),
            "idx_pipeline_metrics_profile_created_at",
        )
        and _has_index(
            connection,
            "pipeline_metrics",
            ("interaction_id",),
            "idx_pipeline_metrics_interaction_id",
        )
        and _has_index(connection, "pipeline_metrics", ("trace_id",))
        and _has_index(
            connection,
            "pedagogical_report_cache",
            ("profile_id", "subject_key", "generated_at"),
            "idx_pedagogical_report_profile_subject",
        )
        and _has_index(
            connection,
            "pedagogical_report_cache",
            ("subject_key", "generated_at"),
            "idx_pedagogical_report_subject_generated",
        )
    )


def _repair_current_schema_indexes(connection: sqlite3.Connection) -> None:
    required_indexes = (
        (
            "student_interactions",
            "idx_student_interactions_profile_timestamp",
            ("profile_id", "timestamp"),
        ),
        (
            "student_interactions",
            "idx_student_interactions_profile_type_timestamp",
            ("profile_id", "interaction_type", "timestamp", "id"),
        ),
        (
            "pipeline_metrics",
            "idx_pipeline_metrics_profile_created_at",
            ("profile_id", "created_at"),
        ),
        (
            "pipeline_metrics",
            "idx_pipeline_metrics_interaction_id",
            ("interaction_id",),
        ),
        (
            "pedagogical_report_cache",
            "idx_pedagogical_report_profile_subject",
            ("profile_id", "subject_key", "generated_at"),
        ),
        (
            "pedagogical_report_cache",
            "idx_pedagogical_report_subject_generated",
            ("subject_key", "generated_at"),
        ),
    )
    for table, name, columns in required_indexes:
        if not _has_index(connection, table, columns, name):
            connection.execute(f"DROP INDEX IF EXISTS {name}")
    connection.execute(
        """
        DELETE FROM pedagogical_report_cache
        WHERE period_start IS NULL
          AND period_end IS NULL
          AND id NOT IN (
              SELECT MAX(id)
              FROM pedagogical_report_cache
              WHERE period_start IS NULL AND period_end IS NULL
              GROUP BY profile_id, subject_key, analytics_version, source_interaction_hash
          )
        """
    )
    connection.execute(
        """
        DELETE FROM pedagogical_report_cache
        WHERE period_start IS NULL
          AND period_end IS NOT NULL
          AND id NOT IN (
              SELECT MAX(id)
              FROM pedagogical_report_cache
              WHERE period_start IS NULL AND period_end IS NOT NULL
              GROUP BY profile_id, subject_key, period_end, analytics_version, source_interaction_hash
          )
        """
    )
    connection.execute(
        """
        DELETE FROM pedagogical_report_cache
        WHERE period_start IS NOT NULL
          AND period_end IS NULL
          AND id NOT IN (
              SELECT MAX(id)
              FROM pedagogical_report_cache
              WHERE period_start IS NOT NULL AND period_end IS NULL
              GROUP BY profile_id, subject_key, period_start, analytics_version, source_interaction_hash
          )
        """
    )
    _create_current_tables(connection)


def _migrate_legacy_schema(connection: sqlite3.Connection) -> None:
    existing_tables = {
        row["name"]
        for row in connection.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table'"
        ).fetchall()
        if row["name"] in _LEARNING_TABLES
    }
    legacy_tables = {table: f"_legacy_{table}" for table in existing_tables}

    connection.execute("PRAGMA foreign_keys = OFF")
    try:
        connection.execute("BEGIN IMMEDIATE")
        for table, legacy_table in legacy_tables.items():
            connection.execute(f"ALTER TABLE {table} RENAME TO {legacy_table}")
        _create_current_tables(connection)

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
                WHERE profile_id IS NOT NULL
                  AND student_id IS NOT NULL
                  AND role IN ('student', 'teacher', 'admin')
                ORDER BY rowid
                """
            )

        if "student_interactions" in legacy_tables:
            legacy_interactions = legacy_tables["student_interactions"]
            legacy_interaction_columns = _table_columns(connection, legacy_interactions)
            dok_source = _sql_column_or_literal(legacy_interaction_columns, "dok_source", "'legacy'")
            dok_methodology_version = _sql_column_or_literal(
                legacy_interaction_columns,
                "dok_methodology_version",
                "'legacy_unknown'",
            )
            dok_prompt_version = _sql_column_or_literal(
                legacy_interaction_columns,
                "dok_prompt_version",
                "NULL",
            )
            dok_classifier_model = _sql_column_or_literal(
                legacy_interaction_columns,
                "dok_classifier_model",
                "NULL",
            )
            dok_rationale = _sql_column_or_literal(
                legacy_interaction_columns,
                "dok_rationale",
                "'legacy DOK provenance unavailable'",
            )
            interaction_type = _sql_column_or_literal(
                legacy_interaction_columns,
                "interaction_type",
                "'legacy'",
            )
            interaction_type_confidence = _sql_column_or_literal(
                legacy_interaction_columns,
                "interaction_type_confidence",
                "0.0",
            )
            interaction_type_reason = _sql_column_or_literal(
                legacy_interaction_columns,
                "interaction_type_reason",
                "'legacy interaction semantics unavailable'",
            )
            learning_eligible = _sql_column_or_literal(
                legacy_interaction_columns,
                "learning_eligible",
                "0",
            )
            connection.execute(
                f"""
                INSERT OR IGNORE INTO student_interactions
                    (interaction_id, student_id, profile_id, chat_id, question, answer,
                     dok_level, dok_confidence, dok_source, dok_methodology_version,
                     dok_prompt_version, dok_classifier_model, dok_rationale,
                     interaction_type, interaction_type_confidence, interaction_type_reason,
                     learning_eligible, theme, subject, timestamp, model, lumia_version,
                     trace_id)
                SELECT interaction_id, students.student_id, interaction.profile_id,
                       chat_id, question, answer, dok_level, dok_confidence,
                       {dok_source}, {dok_methodology_version}, {dok_prompt_version},
                       {dok_classifier_model}, {dok_rationale}, {interaction_type},
                       {interaction_type_confidence}, {interaction_type_reason},
                       {learning_eligible},
                       theme, subject, timestamp, model, lumia_version, trace_id
                FROM {legacy_interactions} AS interaction
                JOIN students
                  ON students.profile_id = interaction.profile_id
                 AND (
                    interaction.student_id IS NULL
                    OR students.student_id = interaction.student_id
                 )
                WHERE dok_level BETWEEN 1 AND 4
                  AND dok_confidence BETWEEN 0 AND 1
                ORDER BY interaction.rowid
                """
            )

        if "student_learning_profiles" in legacy_tables:
            legacy_profiles = legacy_tables["student_learning_profiles"]
            legacy_profile_columns = _table_columns(connection, legacy_profiles)
            source_interaction_count = _sql_column_or_literal(
                legacy_profile_columns,
                "source_interaction_count",
                "0",
            )
            source_interaction_hash = _sql_column_or_literal(
                legacy_profile_columns,
                "source_interaction_hash",
                "NULL",
            )
            computed_at = _sql_column_or_literal(
                legacy_profile_columns,
                "computed_at",
                "profile.updated_at",
            )
            connection.execute(
                f"""
                INSERT OR IGNORE INTO student_learning_profiles
                    (student_id, profile_id, cognitive_profile_json, dok_distribution_json,
                     analysis_version, model, lumia_version, created_at, updated_at,
                     source_interaction_count, source_interaction_hash, computed_at)
                SELECT students.student_id, profile.profile_id, profile.cognitive_profile_json,
                       profile.dok_distribution_json, profile.analysis_version, profile.model,
                       profile.lumia_version, profile.created_at, profile.updated_at,
                       {source_interaction_count}, {source_interaction_hash}, {computed_at}
                FROM {legacy_profiles} AS profile
                JOIN students
                  ON students.profile_id = profile.profile_id
                 AND (
                    profile.student_id IS NULL
                    OR students.student_id = profile.student_id
                 )
                ORDER BY profile.rowid
                """
            )

        if "pipeline_metrics" in legacy_tables:
            legacy_metrics = legacy_tables["pipeline_metrics"]
            legacy_columns = _table_columns(connection, legacy_metrics)
            profile_id = (
                "COALESCE(metric.profile_id, student.profile_id)"
                if "profile_id" in legacy_columns
                else "student.profile_id"
            )
            identity_matches = []
            identity_consistency = []
            if "student_id" in legacy_columns:
                identity_matches.append(
                    "(metric.student_id IS NOT NULL AND student.student_id = metric.student_id)"
                )
                identity_consistency.append(
                    "(metric.student_id IS NULL OR student.student_id = metric.student_id)"
                )
            if "profile_id" in legacy_columns:
                identity_matches.append(
                    "(metric.profile_id IS NOT NULL AND student.profile_id = metric.profile_id)"
                )
                identity_consistency.append(
                    "(metric.profile_id IS NULL OR student.profile_id = metric.profile_id)"
                )
            identity_match = " OR ".join(identity_matches) or "0"
            identity_filter = " AND ".join(identity_consistency) or "1"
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
                f" AND student_interactions.profile_id = {profile_id}"
                " AND student_interactions.student_id = student.student_id"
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
                  ON ({identity_match})
                 AND ({identity_filter})
                WHERE metric.trace_id IS NOT NULL
                ORDER BY metric.rowid
                """
            )

        for legacy_table in legacy_tables.values():
            connection.execute(f"DROP TABLE {legacy_table}")
        _create_current_tables(connection)
        violations = connection.execute("PRAGMA foreign_key_check").fetchall()
        if violations:
            raise sqlite3.IntegrityError(f"foreign key violations after migration: {violations}")
        connection.execute("COMMIT")
    except Exception:
        connection.execute("ROLLBACK")
        raise
    finally:
        connection.execute("PRAGMA foreign_keys = ON")


def init_learning_store(db_path: Path | str | None = None) -> None:
    global _db_path
    if db_path is not None:
        _db_path = Path(db_path)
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
            if _has_current_schema_structure(connection):
                _repair_current_schema_indexes(connection)
            else:
                _migrate_legacy_schema(connection)


def upsert_student(
    student_id: str,
    sigaa_user_id: str,
    name: str,
    role: str,
    subjects: list[str],
) -> dict:
    now = time.time()
    with _connect() as connection:
        existing = connection.execute(
            "SELECT profile_id FROM students WHERE student_id = ?", (student_id,)
        ).fetchone()
        profile_id = existing["profile_id"] if existing else str(uuid.uuid4())
        connection.execute(
            """
            INSERT INTO students
                (student_id, sigaa_user_id, profile_id, name, role, subjects_json,
                 created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(student_id) DO UPDATE SET
                sigaa_user_id = excluded.sigaa_user_id,
                name = excluded.name,
                role = excluded.role,
                subjects_json = excluded.subjects_json,
                updated_at = excluded.updated_at
            """,
            (student_id, sigaa_user_id, profile_id, name, role, _json(subjects), now, now),
        )
        return _row_to_dict(
            connection.execute("SELECT * FROM students WHERE student_id = ?", (student_id,)).fetchone()
        )


def get_student_by_user_id(user_id: str) -> dict | None:
    with _connect() as connection:
        return _row_to_dict(
            connection.execute("SELECT * FROM students WHERE student_id = ?", (user_id,)).fetchone()
        )


def get_student_by_profile_id(profile_id: str) -> dict | None:
    with _connect() as connection:
        return _row_to_dict(
            connection.execute("SELECT * FROM students WHERE profile_id = ?", (profile_id,)).fetchone()
        )


def resolve_profile_id(user_id: str) -> str | None:
    student = get_student_by_user_id(user_id)
    return student["profile_id"] if student is not None else None


def ensure_student_for_user(user_id: str, subjects: list[str]) -> dict:
    student = get_student_by_user_id(user_id)
    if student is not None:
        return student
    return upsert_student(
        student_id=user_id,
        sigaa_user_id=user_id,
        name=user_id,
        role="student",
        subjects=subjects,
    )


def get_student(student_id: str) -> dict | None:
    return get_student_by_user_id(student_id)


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
    model: str | None,
    lumia_version: str | None,
    trace_id: str | None,
    *,
    timestamp: float | None = None,
    dok_source: str | None = None,
    dok_methodology_version: str | None = None,
    dok_prompt_version: str | None = None,
    dok_classifier_model: str | None = None,
    dok_rationale: str | None = None,
    interaction_type: str = "academic",
    interaction_type_confidence: float = 1.0,
    interaction_type_reason: str | None = None,
    learning_eligible: bool = True,
) -> dict:
    if type(dok_level) is not int or dok_level not in {1, 2, 3, 4}:
        raise ValueError("dok_level must be between 1 and 4")
    confidence = max(0.0, min(1.0, float(dok_confidence)))
    resolved_dok_source = dok_source or "legacy"
    resolved_dok_methodology_version = dok_methodology_version or "legacy_unknown"
    resolved_dok_rationale = dok_rationale or "legacy DOK provenance unavailable"
    interaction_id = str(uuid.uuid4())
    with _connect() as connection:
        connection.execute(
            """
            INSERT INTO student_interactions
                (interaction_id, student_id, profile_id, chat_id, question, answer,
                  dok_level, dok_confidence, dok_source, dok_methodology_version,
                  dok_prompt_version, dok_classifier_model, dok_rationale,
                  interaction_type, interaction_type_confidence, interaction_type_reason,
                  learning_eligible, theme, subject, timestamp, model, lumia_version,
                  trace_id)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (interaction_id, student_id, profile_id, chat_id, question, answer, dok_level,
             confidence, resolved_dok_source, resolved_dok_methodology_version,
             dok_prompt_version, dok_classifier_model, resolved_dok_rationale, interaction_type,
             interaction_type_confidence, interaction_type_reason, learning_eligible, theme,
             subject, timestamp if timestamp is not None else time.time(), model,
             lumia_version, trace_id),
        )
        return _row_to_dict(
            connection.execute(
                "SELECT * FROM student_interactions WHERE interaction_id = ?", (interaction_id,)
            ).fetchone()
        )


def list_student_interactions_by_profile_id(
    profile_id: str, limit: int | None = 100
) -> list[dict]:
    effective_limit = -1 if limit is None else max(0, limit)
    with _connect() as connection:
        rows = connection.execute(
            """
            SELECT * FROM (
                SELECT *
                FROM student_interactions
                WHERE profile_id = ?
                ORDER BY timestamp DESC
                LIMIT ?
            )
            ORDER BY timestamp ASC
            """,
            (profile_id, effective_limit),
        ).fetchall()
        return [dict(row) for row in rows]


def list_academic_interactions_by_profile_id(
    profile_id: str, limit: int | None = None
) -> list[dict]:
    effective_limit = -1 if limit is None else max(0, limit)
    with _connect() as connection:
        rows = connection.execute(
            """
            SELECT * FROM (
                SELECT *
                FROM student_interactions
                WHERE profile_id = ?
                  AND interaction_type = 'academic'
                  AND learning_eligible = 1
                ORDER BY timestamp DESC, id DESC
                LIMIT ?
            )
            ORDER BY timestamp ASC, id ASC
            """,
            (profile_id, effective_limit),
        ).fetchall()
        return [dict(row) for row in rows]


def list_academic_interactions_for_profiles(
    profile_ids: list[str],
    limit: int | None = None,
) -> list[dict]:
    if not profile_ids:
        return []
    effective_limit = -1 if limit is None else max(0, limit)
    placeholders = ",".join("?" for _ in profile_ids)
    with _connect() as connection:
        rows = connection.execute(
            f"""
            SELECT *
            FROM student_interactions
            WHERE profile_id IN ({placeholders})
              AND interaction_type = 'academic'
              AND learning_eligible = 1
            ORDER BY timestamp ASC, id ASC
            LIMIT ?
            """,
            (*profile_ids, effective_limit),
        ).fetchall()
        return [dict(row) for row in rows]


def build_interaction_evidence_hash(interactions: list[dict]) -> str:
    source_rows = [
        {
            "interaction_id": interaction.get("interaction_id"),
            "profile_id": interaction.get("profile_id"),
            "subject": interaction.get("subject"),
            "dok_level": interaction.get("dok_level"),
            "dok_confidence": interaction.get("dok_confidence"),
            "dok_source": interaction.get("dok_source"),
            "timestamp": interaction.get("timestamp"),
            "theme": interaction.get("theme"),
        }
        for interaction in sorted(
            interactions,
            key=lambda item: (
                item.get("timestamp") or 0,
                item.get("interaction_id") or "",
            ),
        )
    ]
    payload = json.dumps(source_rows, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def list_student_interactions(student_id: str, limit: int | None = 100) -> list[dict]:
    profile_id = resolve_profile_id(student_id)
    if profile_id is None:
        return []
    return list_student_interactions_by_profile_id(profile_id, limit=limit)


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
    computed_at: float | None = None,
) -> dict:
    now = time.time()
    with _connect() as connection:
        connection.execute(
            """
            INSERT INTO student_learning_profiles
                (student_id, profile_id, cognitive_profile_json, dok_distribution_json,
                  analysis_version, model, lumia_version, created_at, updated_at,
                  source_interaction_count, source_interaction_hash, computed_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(student_id) DO UPDATE SET
                profile_id = excluded.profile_id,
                cognitive_profile_json = excluded.cognitive_profile_json,
                dok_distribution_json = excluded.dok_distribution_json,
                analysis_version = excluded.analysis_version,
                model = excluded.model,
                lumia_version = excluded.lumia_version,
                updated_at = excluded.updated_at,
                source_interaction_count = excluded.source_interaction_count,
                source_interaction_hash = excluded.source_interaction_hash,
                computed_at = excluded.computed_at
            """,
            (student_id, profile_id, _json(cognitive_profile), _json(dok_distribution),
             analysis_version, model, lumia_version, now, now, source_interaction_count,
             source_interaction_hash, computed_at if computed_at is not None else now),
        )
        return _row_to_dict(
            connection.execute(
                "SELECT * FROM student_learning_profiles WHERE student_id = ?", (student_id,)
            ).fetchone()
        )


def get_student_learning_profile_by_profile_id(profile_id: str) -> dict | None:
    with _connect() as connection:
        return _row_to_dict(
            connection.execute(
                "SELECT * FROM student_learning_profiles WHERE profile_id = ?", (profile_id,)
            ).fetchone()
        )


def get_student_learning_profile(student_id: str) -> dict | None:
    profile_id = resolve_profile_id(student_id)
    if profile_id is None:
        return None
    return get_student_learning_profile_by_profile_id(profile_id)


def _source_interaction_hash(interactions: list[dict]) -> str:
    source_rows = [
        {
            "interaction_id": interaction["interaction_id"],
            "dok_level": interaction["dok_level"],
            "dok_confidence": interaction["dok_confidence"],
            "dok_source": interaction["dok_source"],
            "timestamp": interaction["timestamp"],
        }
        for interaction in interactions
    ]
    payload = json.dumps(source_rows, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def rebuild_learning_profile_by_profile_id(
    profile_id: str,
    model: str | None,
    lumia_version: str | None,
) -> dict | None:
    from app.services.cognitive_progression_service import (
        analyze_cognitive_progression,
        build_dok_distribution,
    )

    student = get_student_by_profile_id(profile_id)
    if student is None:
        return None

    interactions = list_academic_interactions_by_profile_id(profile_id, limit=None)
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
        source_interaction_hash=_source_interaction_hash(interactions),
        computed_at=time.time(),
    )


def rebuild_learning_profile(
    student_id: str,
    model: str | None,
    lumia_version: str | None,
) -> dict | None:
    profile_id = resolve_profile_id(student_id)
    if profile_id is None:
        return None
    return rebuild_learning_profile_by_profile_id(
        profile_id,
        model=model,
        lumia_version=lumia_version,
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
    profile_id: str | None = None,
    stage_statuses: dict | None = None,
    classifier_metadata: dict | None = None,
    analysis_metadata: dict | None = None,
) -> dict:
    with _connect() as connection:
        if profile_id is None and student_id is not None:
            student = connection.execute(
                "SELECT profile_id FROM students WHERE student_id = ?", (student_id,)
            ).fetchone()
            profile_id = student["profile_id"] if student is not None else None
        connection.execute(
            """
            INSERT INTO pipeline_metrics
                (trace_id, student_id, profile_id, chat_id, subject, pipeline_times_json,
                 tokens_json, processing_times_json, stage_statuses_json,
                 classifier_metadata_json, analysis_metadata_json, status, model,
                 lumia_version, interaction_id, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(trace_id) DO UPDATE SET
                student_id = excluded.student_id,
                profile_id = excluded.profile_id,
                chat_id = excluded.chat_id,
                subject = excluded.subject,
                pipeline_times_json = excluded.pipeline_times_json,
                tokens_json = excluded.tokens_json,
                processing_times_json = excluded.processing_times_json,
                stage_statuses_json = excluded.stage_statuses_json,
                classifier_metadata_json = excluded.classifier_metadata_json,
                analysis_metadata_json = excluded.analysis_metadata_json,
                status = excluded.status,
                model = excluded.model,
                lumia_version = excluded.lumia_version,
                interaction_id = excluded.interaction_id
            """,
            (trace_id, student_id, profile_id, chat_id, subject, _json(pipeline_times),
             _json(tokens), _json(processing_times), _json(stage_statuses or {}),
             _json(classifier_metadata or {}), _json(analysis_metadata or {}), status, model,
             lumia_version, interaction_id, time.time()),
        )
        return _row_to_dict(
            connection.execute("SELECT * FROM pipeline_metrics WHERE trace_id = ?", (trace_id,)).fetchone()
        )


def list_pipeline_metrics_by_trace_ids(trace_ids: list[str]) -> dict[str, dict]:
    effective_trace_ids = [trace_id for trace_id in trace_ids if trace_id]
    if not effective_trace_ids:
        return {}
    placeholders = ",".join("?" for _ in effective_trace_ids)
    with _connect() as connection:
        rows = connection.execute(
            f"""
            SELECT *
            FROM pipeline_metrics
            WHERE trace_id IN ({placeholders})
            """,
            effective_trace_ids,
        ).fetchall()
        return {row["trace_id"]: dict(row) for row in rows}


def list_academic_interactions(limit: int | None = None) -> list[dict]:
    effective_limit = -1 if limit is None else max(0, limit)
    with _connect() as connection:
        rows = connection.execute(
            """
            SELECT *
            FROM student_interactions
            WHERE interaction_type = 'academic'
              AND learning_eligible = 1
            ORDER BY timestamp ASC, id ASC
            LIMIT ?
            """,
            (effective_limit,),
        ).fetchall()
        return [dict(row) for row in rows]


def list_students_with_academic_evidence() -> list[dict]:
    with _connect() as connection:
        rows = connection.execute(
            """
            SELECT DISTINCT students.*
            FROM students
            JOIN student_interactions
              ON student_interactions.profile_id = students.profile_id
             AND student_interactions.student_id = students.student_id
            WHERE student_interactions.interaction_type = 'academic'
              AND student_interactions.learning_eligible = 1
            ORDER BY students.name, students.student_id
            """
        ).fetchall()
        return [dict(row) for row in rows]


def save_pedagogical_report_cache(
    profile_id: str,
    student_id: str,
    subject_key: str,
    display_name: str,
    period_start: float | None,
    period_end: float | None,
    analytics_version: str,
    source_interaction_count: int,
    source_interaction_hash: str,
    report: dict,
    summary_text: str | None,
    summary_model: str | None,
    summary_prompt_version: str | None,
    summary_prompt_hash: str | None,
    trace_id: str | None,
    status: str,
    error_message: str | None = None,
) -> dict:
    now = time.time()
    report_id = str(uuid.uuid4())
    if period_start is None and period_end is None:
        conflict_target = """
            ON CONFLICT(profile_id, subject_key, analytics_version, source_interaction_hash)
            WHERE period_start IS NULL AND period_end IS NULL
        """
    elif period_start is None:
        conflict_target = """
            ON CONFLICT(profile_id, subject_key, period_end, analytics_version, source_interaction_hash)
            WHERE period_start IS NULL AND period_end IS NOT NULL
        """
    elif period_end is None:
        conflict_target = """
            ON CONFLICT(profile_id, subject_key, period_start, analytics_version, source_interaction_hash)
            WHERE period_start IS NOT NULL AND period_end IS NULL
        """
    else:
        conflict_target = """
            ON CONFLICT(profile_id, subject_key, period_start, period_end, analytics_version, source_interaction_hash)
        """
    with _connect() as connection:
        connection.execute(
            f"""
            INSERT INTO pedagogical_report_cache
                (report_id, profile_id, student_id, subject_key, display_name,
                 period_start, period_end, analytics_version, source_interaction_count,
                 source_interaction_hash, report_json, summary_text, summary_model,
                 summary_prompt_version, summary_prompt_hash, trace_id, status,
                 error_message, generated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            {conflict_target}
            DO UPDATE SET
                report_json = excluded.report_json,
                summary_text = excluded.summary_text,
                summary_model = excluded.summary_model,
                summary_prompt_version = excluded.summary_prompt_version,
                summary_prompt_hash = excluded.summary_prompt_hash,
                trace_id = excluded.trace_id,
                status = excluded.status,
                error_message = excluded.error_message,
                generated_at = excluded.generated_at
            """,
            (
                report_id, profile_id, student_id, subject_key, display_name,
                period_start, period_end, analytics_version, source_interaction_count,
                source_interaction_hash, _json(report), summary_text, summary_model,
                summary_prompt_version, summary_prompt_hash, trace_id, status,
                error_message, now,
            ),
        )
        return _row_to_dict(
            connection.execute(
                """
                SELECT *
                FROM pedagogical_report_cache
                WHERE profile_id = ?
                  AND subject_key = ?
                  AND period_start IS ?
                  AND period_end IS ?
                  AND analytics_version = ?
                  AND source_interaction_hash = ?
                """,
                (profile_id, subject_key, period_start, period_end, analytics_version, source_interaction_hash),
            ).fetchone()
        )


def get_pedagogical_report_cache(
    profile_id: str,
    subject_key: str,
    period_start: float | None,
    period_end: float | None,
    analytics_version: str,
    source_interaction_hash: str,
) -> dict | None:
    with _connect() as connection:
        return _row_to_dict(
            connection.execute(
                """
                SELECT *
                FROM pedagogical_report_cache
                WHERE profile_id = ?
                  AND subject_key = ?
                  AND period_start IS ?
                  AND period_end IS ?
                  AND analytics_version = ?
                  AND source_interaction_hash = ?
                ORDER BY generated_at DESC
                LIMIT 1
                """,
                (profile_id, subject_key, period_start, period_end, analytics_version, source_interaction_hash),
            ).fetchone()
        )
