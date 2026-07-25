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
)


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


def _create_current_tables(connection: sqlite3.Connection) -> None:
    for statement in (
        """
        CREATE TABLE IF NOT EXISTS students (
            profile_id TEXT PRIMARY KEY,
            student_id TEXT NOT NULL UNIQUE,
            sigaa_user_id TEXT NOT NULL,
            name TEXT NOT NULL,
            role TEXT NOT NULL,
            subjects_json TEXT NOT NULL,
            created_at REAL NOT NULL,
            updated_at REAL NOT NULL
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
            dok_level INTEGER NOT NULL,
            dok_confidence REAL NOT NULL,
            theme TEXT,
            subject TEXT,
            timestamp REAL NOT NULL,
            model TEXT,
            lumia_version TEXT,
            trace_id TEXT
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
            updated_at REAL NOT NULL
        )
        """,
        """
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
            interaction_id TEXT REFERENCES student_interactions(interaction_id),
            created_at REAL NOT NULL
        )
        """,
    ):
        connection.execute(statement)


def _table_columns(connection: sqlite3.Connection, table: str) -> set[str]:
    return {
        row["name"]
        for row in connection.execute(f"PRAGMA table_info({table})").fetchall()
    }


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


def _is_current_schema(connection: sqlite3.Connection) -> bool:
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
    return (
        profile_id_column is not None
        and profile_id_column["pk"] == 1
        and "interaction_id" in _table_columns(connection, "pipeline_metrics")
        and _has_foreign_key(
            connection, "student_interactions", "profile_id", "students", "profile_id"
        )
        and _has_foreign_key(
            connection, "student_learning_profiles", "profile_id", "students", "profile_id"
        )
        and _has_foreign_key(
            connection, "pipeline_metrics", "interaction_id", "student_interactions", "interaction_id"
        )
    )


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
                WHERE profile_id IS NOT NULL AND student_id IS NOT NULL
                ORDER BY rowid
                """
            )

        if "student_interactions" in legacy_tables:
            legacy_interactions = legacy_tables["student_interactions"]
            connection.execute(
                f"""
                INSERT OR IGNORE INTO student_interactions
                    (interaction_id, student_id, profile_id, chat_id, question, answer,
                     dok_level, dok_confidence, theme, subject, timestamp, model,
                     lumia_version, trace_id)
                SELECT interaction_id, interaction.student_id, interaction.profile_id,
                       chat_id, question, answer, dok_level, dok_confidence, theme,
                       subject, timestamp, model, lumia_version, trace_id
                FROM {legacy_interactions} AS interaction
                JOIN students ON students.profile_id = interaction.profile_id
                ORDER BY interaction.rowid
                """
            )

        if "student_learning_profiles" in legacy_tables:
            legacy_profiles = legacy_tables["student_learning_profiles"]
            connection.execute(
                f"""
                INSERT OR IGNORE INTO student_learning_profiles
                    (student_id, profile_id, cognitive_profile_json, dok_distribution_json,
                     analysis_version, model, lumia_version, created_at, updated_at)
                SELECT profile.student_id, profile.profile_id, profile.cognitive_profile_json,
                       profile.dok_distribution_json, profile.analysis_version, profile.model,
                       profile.lumia_version, profile.created_at, profile.updated_at
                FROM {legacy_profiles} AS profile
                JOIN students ON students.profile_id = profile.profile_id
                ORDER BY profile.rowid
                """
            )

        if "pipeline_metrics" in legacy_tables:
            legacy_metrics = legacy_tables["pipeline_metrics"]
            legacy_columns = _table_columns(connection, legacy_metrics)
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
                    (trace_id, student_id, chat_id, subject, pipeline_times_json,
                     tokens_json, processing_times_json, status, model, lumia_version,
                     interaction_id, created_at)
                SELECT trace_id, student_id, chat_id, subject, pipeline_times_json,
                       tokens_json, processing_times_json, status, model, lumia_version,
                       {interaction_id}, created_at
                FROM {legacy_metrics} AS metric
                ORDER BY metric.rowid
                """
            )

        for legacy_table in legacy_tables.values():
            connection.execute(f"DROP TABLE {legacy_table}")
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


def get_student(student_id: str) -> dict | None:
    with _connect() as connection:
        return _row_to_dict(
            connection.execute("SELECT * FROM students WHERE student_id = ?", (student_id,)).fetchone()
        )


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
    timestamp: float | None = None,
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
                 dok_level, dok_confidence, theme, subject, timestamp, model,
                 lumia_version, trace_id)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (interaction_id, student_id, profile_id, chat_id, question, answer, dok_level,
             confidence, theme, subject, timestamp if timestamp is not None else time.time(),
             model, lumia_version, trace_id),
        )
        return _row_to_dict(
            connection.execute(
                "SELECT * FROM student_interactions WHERE interaction_id = ?", (interaction_id,)
            ).fetchone()
        )


def list_student_interactions(student_id: str, limit: int | None = 100) -> list[dict]:
    effective_limit = -1 if limit is None else max(0, limit)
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
            (student_id, effective_limit),
        ).fetchall()
        return [dict(row) for row in rows]


def save_student_learning_profile(
    student_id: str,
    profile_id: str,
    cognitive_profile: dict,
    dok_distribution: dict,
    analysis_version: str,
    model: str | None,
    lumia_version: str | None,
) -> dict:
    now = time.time()
    with _connect() as connection:
        connection.execute(
            """
            INSERT INTO student_learning_profiles
                (student_id, profile_id, cognitive_profile_json, dok_distribution_json,
                 analysis_version, model, lumia_version, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(student_id) DO UPDATE SET
                profile_id = excluded.profile_id,
                cognitive_profile_json = excluded.cognitive_profile_json,
                dok_distribution_json = excluded.dok_distribution_json,
                analysis_version = excluded.analysis_version,
                model = excluded.model,
                lumia_version = excluded.lumia_version,
                updated_at = excluded.updated_at
            """,
            (student_id, profile_id, _json(cognitive_profile), _json(dok_distribution),
             analysis_version, model, lumia_version, now, now),
        )
        return _row_to_dict(
            connection.execute(
                "SELECT * FROM student_learning_profiles WHERE student_id = ?", (student_id,)
            ).fetchone()
        )


def get_student_learning_profile(student_id: str) -> dict | None:
    with _connect() as connection:
        return _row_to_dict(
            connection.execute(
                "SELECT * FROM student_learning_profiles WHERE student_id = ?", (student_id,)
            ).fetchone()
        )


def rebuild_learning_profile(
    student_id: str,
    model: str | None,
    lumia_version: str | None,
) -> dict | None:
    from app.services.cognitive_progression_service import (
        analyze_cognitive_progression,
        build_dok_distribution,
    )

    student = get_student(student_id)
    if student is None:
        return None

    interactions = list_student_interactions(student_id, limit=None)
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
) -> dict:
    with _connect() as connection:
        connection.execute(
            """
            INSERT INTO pipeline_metrics
                (trace_id, student_id, chat_id, subject, pipeline_times_json, tokens_json,
                 processing_times_json, status, model, lumia_version, interaction_id, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(trace_id) DO UPDATE SET
                student_id = excluded.student_id,
                chat_id = excluded.chat_id,
                subject = excluded.subject,
                pipeline_times_json = excluded.pipeline_times_json,
                tokens_json = excluded.tokens_json,
                processing_times_json = excluded.processing_times_json,
                status = excluded.status,
                model = excluded.model,
                lumia_version = excluded.lumia_version,
                interaction_id = excluded.interaction_id
            """,
            (trace_id, student_id, chat_id, subject, _json(pipeline_times), _json(tokens),
             _json(processing_times), status, model, lumia_version, interaction_id, time.time()),
        )
        return _row_to_dict(
            connection.execute("SELECT * FROM pipeline_metrics WHERE trace_id = ?", (trace_id,)).fetchone()
        )
