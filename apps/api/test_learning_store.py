import json
import sqlite3

import pytest

from app.services import learning_store


def test_init_learning_store_creates_required_tables(tmp_path):
    db_path = tmp_path / "learning.sqlite3"

    learning_store.init_learning_store(db_path)

    with sqlite3.connect(db_path) as conn:
        tables = {
            row[0]
            for row in conn.execute(
                "select name from sqlite_master where type = 'table'"
            ).fetchall()
        }

    assert {
        "students",
        "student_interactions",
        "student_learning_profiles",
        "pipeline_metrics",
    }.issubset(tables)


def test_upsert_student_generates_and_reuses_profile_id(tmp_path):
    db_path = tmp_path / "learning.sqlite3"
    learning_store.init_learning_store(db_path)

    first = learning_store.upsert_student(
        student_id="alice",
        sigaa_user_id="alice.sigaa",
        name="Alice",
        role="student",
        subjects=["CALCULO_I"],
    )
    second = learning_store.upsert_student(
        student_id="alice",
        sigaa_user_id="alice.sigaa",
        name="Alice Silva",
        role="student",
        subjects=["CALCULO_I", "FISICA_I"],
    )

    assert first["profile_id"] == second["profile_id"]
    assert second["name"] == "Alice Silva"
    assert json.loads(second["subjects_json"]) == ["CALCULO_I", "FISICA_I"]


def test_profile_identity_helpers_resolve_user_boundary_and_profile_reads(tmp_path):
    learning_store.init_learning_store(tmp_path / "learning.sqlite3")
    student = learning_store.upsert_student(
        "alice", "alice.sigaa", "Alice", "student", ["CALCULO_I"]
    )

    assert learning_store.resolve_profile_id("alice") == student["profile_id"]
    assert learning_store.resolve_profile_id("missing") is None
    assert learning_store.get_student_by_user_id("alice")["profile_id"] == student["profile_id"]
    assert (
        learning_store.get_student_by_profile_id(student["profile_id"])["student_id"] == "alice"
    )

    learning_store.save_student_interaction(
        student_id="alice",
        profile_id=student["profile_id"],
        chat_id="chat-1",
        question="O que e derivada?",
        answer="Answer",
        dok_level=1,
        dok_confidence=0.6,
        theme=None,
        subject="CALCULO_I",
        model="test-model",
        lumia_version="test-version",
        trace_id="trace-1",
    )

    interactions = learning_store.list_student_interactions_by_profile_id(student["profile_id"])
    assert len(interactions) == 1
    assert interactions[0]["profile_id"] == student["profile_id"]


def test_profile_identity_helpers_create_students_and_read_profile_cache(tmp_path):
    learning_store.init_learning_store(tmp_path / "learning.sqlite3")

    first = learning_store.ensure_student_for_user("alice", ["CALCULO_I"])
    second = learning_store.ensure_student_for_user("alice", ["FISICA_I"])
    profile = learning_store.save_student_learning_profile(
        student_id="alice",
        profile_id=first["profile_id"],
        cognitive_profile={"observations": []},
        dok_distribution={"total": 0},
        analysis_version="cognitive_progression_v1",
        model="test-model",
        lumia_version="test-version",
    )

    assert first["profile_id"] == second["profile_id"]
    assert first["sigaa_user_id"] == "alice"
    assert first["name"] == "alice"
    assert first["role"] == "student"
    assert (
        learning_store.get_student_learning_profile_by_profile_id(first["profile_id"])
        == profile
    )


def test_student_interaction_round_trips_and_orders_by_timestamp(tmp_path):
    learning_store.init_learning_store(tmp_path / "learning.sqlite3")
    student = learning_store.upsert_student(
        "alice", "alice.sigaa", "Alice", "student", ["CALCULO_I"]
    )

    first = learning_store.save_student_interaction(
        student_id="alice",
        profile_id=student["profile_id"],
        chat_id="chat-1",
        question="O que e derivada?",
        answer="Derivada mede taxa de variacao.",
        dok_level=1,
        dok_confidence=0.82,
        theme="Definicao de derivada",
        subject="CALCULO_I",
        model="test-model",
        lumia_version="test-version",
        trace_id="trace-1",
        timestamp=10,
    )
    learning_store.save_student_interaction(
        student_id="alice",
        profile_id=student["profile_id"],
        chat_id="chat-1",
        question="Justifique a regra.",
        answer="Porque...",
        dok_level=3,
        dok_confidence=1.4,
        theme="Regra",
        subject="CALCULO_I",
        model="test-model",
        lumia_version="test-version",
        trace_id="trace-2",
        timestamp=20,
    )

    interactions = learning_store.list_student_interactions("alice")

    assert interactions[0]["interaction_id"] == first["interaction_id"]
    assert interactions[0]["question"] == "O que e derivada?"
    assert interactions[0]["dok_confidence"] == 0.82
    assert interactions[1]["dok_confidence"] == 1.0


def test_student_interaction_round_trips_dok_provenance(tmp_path):
    learning_store.init_learning_store(tmp_path / "learning.sqlite3")
    student = learning_store.upsert_student("alice", "alice.sigaa", "Alice", "student", [])

    row = learning_store.save_student_interaction(
        student_id="alice",
        profile_id=student["profile_id"],
        chat_id="chat-1",
        question="Question",
        answer="Answer",
        dok_level=2,
        dok_confidence=0.35,
        dok_source="heuristic",
        dok_methodology_version="webb_dok_cognitive_load_v1",
        dok_prompt_version=None,
        dok_classifier_model=None,
        dok_rationale="fallback uncertainty",
        theme=None,
        subject="CALCULO_I",
        model="answer-model",
        lumia_version="test-version",
        trace_id="trace-1",
    )

    assert row["dok_source"] == "heuristic"
    assert row["dok_methodology_version"] == "webb_dok_cognitive_load_v1"
    assert row["dok_rationale"] == "fallback uncertainty"


def test_student_interactions_limit_uses_most_recent_rows_in_chronological_order(tmp_path):
    learning_store.init_learning_store(tmp_path / "learning.sqlite3")
    student = learning_store.upsert_student(
        "alice", "alice.sigaa", "Alice", "student", ["CALCULO_I"]
    )

    for index in range(105):
        learning_store.save_student_interaction(
            student_id="alice",
            profile_id=student["profile_id"],
            chat_id="chat-1",
            question=f"Question {index}",
            answer="Answer",
            dok_level=(index % 4) + 1,
            dok_confidence=0.5,
            theme=None,
            subject="CALCULO_I",
            model="test-model",
            lumia_version="test-version",
            trace_id=f"trace-{index}",
            timestamp=float(index),
        )

    interactions = learning_store.list_student_interactions("alice", limit=100)

    assert len(interactions) == 100
    assert interactions[0]["question"] == "Question 5"
    assert interactions[-1]["question"] == "Question 104"
    assert [item["timestamp"] for item in interactions] == sorted(
        item["timestamp"] for item in interactions
    )


def test_student_interaction_rejects_invalid_dok_level(tmp_path):
    learning_store.init_learning_store(tmp_path / "learning.sqlite3")

    try:
        learning_store.save_student_interaction(
            student_id="alice",
            profile_id="profile",
            chat_id="chat-1",
            question="Question",
            answer="Answer",
            dok_level=5,
            dok_confidence=0.5,
            theme=None,
            subject=None,
            model=None,
            lumia_version=None,
            trace_id=None,
        )
    except ValueError as error:
        assert "dok_level" in str(error)
    else:
        raise AssertionError("invalid DOK level should be rejected")


@pytest.mark.parametrize("dok_level", [1.0, True])
def test_student_interaction_rejects_non_integer_dok_level(tmp_path, dok_level):
    learning_store.init_learning_store(tmp_path / "learning.sqlite3")

    with pytest.raises(ValueError, match="dok_level"):
        learning_store.save_student_interaction(
            student_id="alice",
            profile_id="profile",
            chat_id="chat-1",
            question="Question",
            answer="Answer",
            dok_level=dok_level,
            dok_confidence=0.5,
            theme=None,
            subject=None,
            model=None,
            lumia_version=None,
            trace_id=None,
        )


def test_learning_profile_and_pipeline_metrics_round_trip_json(tmp_path):
    db_path = tmp_path / "learning.sqlite3"
    learning_store.init_learning_store(db_path)
    student = learning_store.upsert_student(
        "alice", "alice.sigaa", "Alice", "student", ["CALCULO_I"]
    )

    profile = learning_store.save_student_learning_profile(
        student_id="alice",
        profile_id=student["profile_id"],
        cognitive_profile={"observations": ["progress"]},
        dok_distribution={"counts": {"1": 2, "2": 1}},
        analysis_version="cognitive_progression_v1",
        model="test-model",
        lumia_version="test-version",
    )
    metrics = learning_store.save_pipeline_metrics(
        trace_id="trace-1",
        student_id="alice",
        chat_id="chat-1",
        subject="CALCULO_I",
        pipeline_times={"total": 1.2},
        tokens={"prompt": 10},
        processing_times={"retrieval": 0.2},
        status="success",
        model="test-model",
        lumia_version="test-version",
    )

    assert json.loads(learning_store.get_student_learning_profile("alice")["cognitive_profile_json"]) == {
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


def test_learning_profile_is_rebuildable_cache_from_interactions(tmp_path):
    learning_store.init_learning_store(tmp_path / "learning.sqlite3")
    student = learning_store.upsert_student(
        "alice", "alice.sigaa", "Alice", "student", ["CALCULO_I"]
    )
    learning_store.save_student_interaction(
        student_id="alice",
        profile_id=student["profile_id"],
        chat_id="chat-1",
        question="O que e derivada?",
        answer="Answer",
        dok_level=1,
        dok_confidence=0.6,
        theme=None,
        subject="CALCULO_I",
        model="test-model",
        lumia_version="test-version",
        trace_id="trace-1",
    )

    rebuilt = learning_store.rebuild_learning_profile(
        "alice",
        model="test-model",
        lumia_version="test-version",
    )

    assert rebuilt["profile_id"] == student["profile_id"]
    assert rebuilt["analysis_version"] == "cognitive_progression_v1"
    assert json.loads(rebuilt["dok_distribution_json"])["total"] == 1


def test_rebuild_learning_profile_uses_complete_interaction_history(tmp_path):
    learning_store.init_learning_store(tmp_path / "learning.sqlite3")
    student = learning_store.upsert_student(
        "alice", "alice.sigaa", "Alice", "student", ["CALCULO_I"]
    )

    for index in range(105):
        learning_store.save_student_interaction(
            student_id="alice",
            profile_id=student["profile_id"],
            chat_id="chat-1",
            question=f"Question {index}",
            answer="Answer",
            dok_level=1 if index < 5 else 2,
            dok_confidence=0.6,
            theme=None,
            subject="CALCULO_I",
            model="test-model",
            lumia_version="test-version",
            trace_id=f"trace-{index}",
            timestamp=float(index),
        )

    rebuilt = learning_store.rebuild_learning_profile(
        "alice",
        model="test-model",
        lumia_version="test-version",
    )

    assert json.loads(rebuilt["dok_distribution_json"])["total"] == 105
    assert json.loads(rebuilt["dok_distribution_json"])["counts"] == {
        "1": 5,
        "2": 100,
        "3": 0,
        "4": 0,
    }


def test_profile_rebuild_uses_only_learning_eligible_academic_interactions(tmp_path):
    learning_store.init_learning_store(tmp_path / "learning.sqlite3")
    student = learning_store.upsert_student("alice", "alice.sigaa", "Alice", "student", [])

    learning_store.save_student_interaction(
        student_id="alice",
        profile_id=student["profile_id"],
        chat_id="chat-1",
        question="Oi",
        answer="Ola",
        dok_level=1,
        dok_confidence=0.6,
        interaction_type="operational",
        interaction_type_confidence=0.9,
        interaction_type_reason="greeting",
        learning_eligible=False,
        theme=None,
        subject="CALCULO_I",
        model="test-model",
        lumia_version="test-version",
        trace_id="trace-operational",
    )
    learning_store.save_student_interaction(
        student_id="alice",
        profile_id=student["profile_id"],
        chat_id="chat-1",
        question="O que e derivada?",
        answer="Answer",
        dok_level=1,
        dok_confidence=0.6,
        interaction_type="academic",
        interaction_type_confidence=0.9,
        interaction_type_reason="academic content",
        learning_eligible=True,
        theme=None,
        subject="CALCULO_I",
        model="test-model",
        lumia_version="test-version",
        trace_id="trace-academic",
    )

    profile = learning_store.rebuild_learning_profile_by_profile_id(
        student["profile_id"],
        model="test-model",
        lumia_version="test-version",
    )

    assert json.loads(profile["dok_distribution_json"])["total"] == 1
    assert profile["source_interaction_count"] == 1


def test_list_academic_interactions_by_profile_id_filters_and_orders_evidence(tmp_path):
    learning_store.init_learning_store(tmp_path / "learning.sqlite3")
    student = learning_store.upsert_student("alice", "alice.sigaa", "Alice", "student", [])
    profile_id = student["profile_id"]

    learning_store.save_student_interaction(
        student_id="alice",
        profile_id=profile_id,
        chat_id="chat-1",
        question="Operational but eligible",
        answer="Answer",
        dok_level=4,
        dok_confidence=0.6,
        interaction_type="operational",
        learning_eligible=True,
        theme=None,
        subject="CALCULO_I",
        model="test-model",
        lumia_version="test-version",
        trace_id="trace-operational",
        timestamp=1.0,
    )
    second = learning_store.save_student_interaction(
        student_id="alice",
        profile_id=profile_id,
        chat_id="chat-1",
        question="Second academic",
        answer="Answer",
        dok_level=2,
        dok_confidence=0.6,
        interaction_type="academic",
        learning_eligible=True,
        theme=None,
        subject="CALCULO_I",
        model="test-model",
        lumia_version="test-version",
        trace_id="trace-second",
        timestamp=3.0,
    )
    first = learning_store.save_student_interaction(
        student_id="alice",
        profile_id=profile_id,
        chat_id="chat-1",
        question="First academic",
        answer="Answer",
        dok_level=1,
        dok_confidence=0.6,
        interaction_type="academic",
        learning_eligible=True,
        theme=None,
        subject="CALCULO_I",
        model="test-model",
        lumia_version="test-version",
        trace_id="trace-first",
        timestamp=2.0,
    )
    learning_store.save_student_interaction(
        student_id="alice",
        profile_id=profile_id,
        chat_id="chat-1",
        question="Academic but ineligible",
        answer="Answer",
        dok_level=3,
        dok_confidence=0.6,
        interaction_type="academic",
        learning_eligible=False,
        theme=None,
        subject="CALCULO_I",
        model="test-model",
        lumia_version="test-version",
        trace_id="trace-ineligible",
        timestamp=4.0,
    )

    interactions = learning_store.list_academic_interactions_by_profile_id(profile_id, limit=None)

    assert [interaction["interaction_id"] for interaction in interactions] == [
        first["interaction_id"],
        second["interaction_id"],
    ]


def test_profile_rebuild_persists_stable_source_interaction_hash(tmp_path):
    learning_store.init_learning_store(tmp_path / "learning.sqlite3")
    student = learning_store.upsert_student("alice", "alice.sigaa", "Alice", "student", [])
    profile_id = student["profile_id"]
    learning_store.save_student_interaction(
        student_id="alice",
        profile_id=profile_id,
        chat_id="chat-1",
        question="O que e derivada?",
        answer="Answer",
        dok_level=1,
        dok_confidence=0.6,
        dok_source="test",
        interaction_type="academic",
        learning_eligible=True,
        theme=None,
        subject="CALCULO_I",
        model="test-model",
        lumia_version="test-version",
        trace_id="trace-academic",
        timestamp=1.0,
    )

    first_profile = learning_store.rebuild_learning_profile_by_profile_id(
        profile_id,
        model="test-model",
        lumia_version="test-version",
    )
    second_profile = learning_store.rebuild_learning_profile_by_profile_id(
        profile_id,
        model="test-model",
        lumia_version="test-version",
    )

    assert first_profile["source_interaction_hash"]
    assert len(first_profile["source_interaction_hash"]) == 64
    assert first_profile["source_interaction_hash"] == second_profile["source_interaction_hash"]


def test_rebuild_learning_profile_returns_none_for_unknown_student(tmp_path):
    learning_store.init_learning_store(tmp_path / "learning.sqlite3")

    rebuilt = learning_store.rebuild_learning_profile(
        "missing",
        model="test-model",
        lumia_version="test-version",
    )

    assert rebuilt is None


def test_foreign_keys_reject_orphan_interaction_and_profile(tmp_path):
    learning_store.init_learning_store(tmp_path / "learning.sqlite3")

    with pytest.raises(sqlite3.IntegrityError):
        learning_store.save_student_interaction(
            student_id="missing",
            profile_id="missing-profile",
            chat_id="chat-1",
            question="Question",
            answer="Answer",
            dok_level=2,
            dok_confidence=0.4,
            theme=None,
            subject="CALCULO_I",
            model="test-model",
            lumia_version="test-version",
            trace_id="trace-orphan",
        )

    with pytest.raises(sqlite3.IntegrityError):
        learning_store.save_student_learning_profile(
            student_id="missing",
            profile_id="missing-profile",
            cognitive_profile={"cache": True},
            dok_distribution={"total": 0},
            analysis_version="cognitive_progression_v1",
            model="test-model",
            lumia_version="test-version",
        )


def test_init_learning_store_migrates_legacy_schema_to_foreign_keys(tmp_path):
    db_path = tmp_path / "learning.sqlite3"
    with sqlite3.connect(db_path) as connection:
        connection.executescript(
            """
            CREATE TABLE students (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                student_id TEXT NOT NULL UNIQUE,
                sigaa_user_id TEXT NOT NULL,
                profile_id TEXT NOT NULL UNIQUE,
                name TEXT NOT NULL,
                role TEXT NOT NULL,
                subjects_json TEXT NOT NULL,
                created_at REAL NOT NULL,
                updated_at REAL NOT NULL
            );
            CREATE TABLE student_interactions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                interaction_id TEXT NOT NULL UNIQUE,
                student_id TEXT NOT NULL,
                profile_id TEXT NOT NULL,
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
            CREATE TABLE student_learning_profiles (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                student_id TEXT NOT NULL UNIQUE,
                profile_id TEXT NOT NULL,
                cognitive_profile_json TEXT NOT NULL,
                dok_distribution_json TEXT NOT NULL,
                analysis_version TEXT NOT NULL,
                model TEXT,
                lumia_version TEXT,
                created_at REAL NOT NULL,
                updated_at REAL NOT NULL
            );
            CREATE TABLE pipeline_metrics (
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
                interaction_id TEXT,
                created_at REAL NOT NULL
            );
            """
        )
        connection.execute(
            "INSERT INTO students VALUES (1, ?, ?, ?, ?, ?, ?, ?, ?)",
            ("alice", "alice.sigaa", "profile-alice", "Alice", "student", "[]", 1.0, 1.0),
        )
        connection.execute(
            "INSERT INTO student_interactions VALUES (1, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            ("interaction-alice", "alice", "profile-alice", "chat-1", "Question", "Answer", 2,
             0.4, None, "CALCULO_I", 1.0, "test-model", "test-version", "trace-alice"),
        )
        connection.execute(
            "INSERT INTO student_interactions VALUES (2, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            ("interaction-orphan", "missing", "profile-missing", "chat-1", "Question", "Answer", 2,
             0.4, None, "CALCULO_I", 2.0, "test-model", "test-version", "trace-orphan"),
        )
        connection.execute(
            "INSERT INTO student_learning_profiles VALUES (1, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            ("alice", "profile-alice", "{}", "{}", "v1", "test-model", "test-version", 1.0, 1.0),
        )
        connection.execute(
            "INSERT INTO student_learning_profiles VALUES (2, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            ("missing", "profile-missing", "{}", "{}", "v1", "test-model", "test-version", 2.0, 2.0),
        )
        connection.execute(
            """
                INSERT INTO pipeline_metrics
                    (id, trace_id, student_id, chat_id, subject, pipeline_times_json,
                     tokens_json, processing_times_json, status, model, lumia_version,
                     interaction_id, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (1, "metric-alice", "alice", "chat-1", "CALCULO_I", "{}", "{}", "{}",
                 "success", "test-model", "test-version", "interaction-alice", 1.0),
            )

    learning_store.init_learning_store(db_path)
    learning_store.init_learning_store(db_path)

    with sqlite3.connect(db_path) as connection:
        interaction_foreign_keys = connection.execute(
            "PRAGMA foreign_key_list(student_interactions)"
        ).fetchall()
        profile_foreign_keys = connection.execute(
            "PRAGMA foreign_key_list(student_learning_profiles)"
        ).fetchall()
        metrics_foreign_keys = connection.execute(
            "PRAGMA foreign_key_list(pipeline_metrics)"
        ).fetchall()
        assert ("profile_id", "students", "profile_id") in {
            (row[3], row[2], row[4]) for row in interaction_foreign_keys
        }
        assert ("profile_id", "students", "profile_id") in {
            (row[3], row[2], row[4]) for row in profile_foreign_keys
        }
        assert ("interaction_id", "student_interactions", "interaction_id") in {
            (row[3], row[2], row[4]) for row in metrics_foreign_keys
        }
        assert connection.execute(
            "SELECT interaction_id FROM student_interactions ORDER BY interaction_id"
        ).fetchall() == [("interaction-alice",)]
        assert connection.execute(
            "SELECT student_id FROM student_learning_profiles"
        ).fetchall() == [("alice",)]
        assert connection.execute(
            "SELECT trace_id, interaction_id FROM pipeline_metrics"
        ).fetchall() == [
            ("metric-alice", "interaction-alice")
        ]

    with learning_store._connect() as connection:
        assert connection.execute("PRAGMA foreign_keys").fetchone()[0] == 1

    with pytest.raises(sqlite3.IntegrityError):
        learning_store.save_student_interaction(
            student_id="missing",
            profile_id="profile-missing",
            chat_id="chat-1",
            question="Question",
            answer="Answer",
            dok_level=2,
            dok_confidence=0.4,
            theme=None,
            subject="CALCULO_I",
            model="test-model",
            lumia_version="test-version",
            trace_id="trace-missing",
        )
    with pytest.raises(sqlite3.IntegrityError):
        learning_store.save_pipeline_metrics(
            trace_id="metric-orphan",
            student_id="alice",
            chat_id="chat-1",
            subject="CALCULO_I",
            pipeline_times={},
            tokens={},
            processing_times={},
            status="success",
            model="test-model",
            lumia_version="test-version",
            interaction_id="interaction-missing",
        )


def test_legacy_migration_drops_unidentified_pipeline_metrics(tmp_path):
    db_path = tmp_path / "learning.sqlite3"
    with sqlite3.connect(db_path) as connection:
        connection.executescript(
            """
            CREATE TABLE students (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                student_id TEXT NOT NULL UNIQUE,
                sigaa_user_id TEXT NOT NULL,
                profile_id TEXT NOT NULL UNIQUE,
                name TEXT NOT NULL,
                role TEXT NOT NULL,
                subjects_json TEXT NOT NULL,
                created_at REAL NOT NULL,
                updated_at REAL NOT NULL
            );
            CREATE TABLE pipeline_metrics (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                trace_id TEXT NOT NULL UNIQUE,
                student_id TEXT,
                profile_id TEXT,
                chat_id TEXT,
                subject TEXT,
                pipeline_times_json TEXT NOT NULL,
                tokens_json TEXT NOT NULL,
                processing_times_json TEXT NOT NULL,
                status TEXT NOT NULL,
                model TEXT,
                lumia_version TEXT,
                interaction_id TEXT,
                created_at REAL NOT NULL
            );
            """
        )
        connection.execute(
            "INSERT INTO students VALUES (1, ?, ?, ?, ?, ?, ?, ?, ?)",
            ("alice", "alice.sigaa", "profile-alice", "Alice", "student", "[]", 1.0, 1.0),
        )
        connection.execute(
            """
            INSERT INTO pipeline_metrics
                (trace_id, student_id, profile_id, chat_id, subject,
                 pipeline_times_json, tokens_json, processing_times_json, status,
                 model, lumia_version, interaction_id, created_at)
            VALUES ('unidentified-metric', NULL, NULL, 'chat-1', 'CALCULO_I',
                    '{}', '{}', '{}', 'error', NULL, 'test-version', NULL, 1.0)
            """
        )

    learning_store.init_learning_store(db_path)

    with sqlite3.connect(db_path) as connection:
        assert connection.execute("SELECT COUNT(*) FROM pipeline_metrics").fetchone()[0] == 0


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
        answer="Answer",
        dok_level=2,
        dok_confidence=0.4,
        theme=None,
        subject="CALCULO_I",
        model="test-model",
        lumia_version="test-version",
        trace_id="trace-1",
    )

    nullable = learning_store.save_pipeline_metrics(
        trace_id="trace-pre-interaction",
        student_id="alice",
        chat_id="chat-1",
        subject="CALCULO_I",
        pipeline_times={"total": 0.1},
        tokens={"total_tokens": 1},
        processing_times={},
        status="error",
        model=None,
        lumia_version="test-version",
        interaction_id=None,
    )
    linked = learning_store.save_pipeline_metrics(
        trace_id="trace-linked",
        student_id="alice",
        chat_id="chat-1",
        subject="CALCULO_I",
        pipeline_times={"total": 0.1},
        tokens={"total_tokens": 1},
        processing_times={},
        status="success",
        model="test-model",
        lumia_version="test-version",
        interaction_id=interaction["interaction_id"],
    )

    assert nullable["interaction_id"] is None
    assert linked["interaction_id"] == interaction["interaction_id"]
    with pytest.raises(sqlite3.IntegrityError):
        learning_store.save_pipeline_metrics(
            trace_id="trace-orphan-metric",
            student_id="alice",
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


def test_pipeline_metrics_requires_profile_identity(tmp_path):
    learning_store.init_learning_store(tmp_path / "learning.sqlite3")

    with pytest.raises(sqlite3.IntegrityError):
        learning_store.save_pipeline_metrics(
            trace_id="trace-without-profile",
            student_id="alice",
            chat_id="chat-1",
            subject="CALCULO_I",
            pipeline_times={"total": 0.1},
            tokens={"total_tokens": 1},
            processing_times={},
            status="error",
            model=None,
            lumia_version="test-version",
            interaction_id=None,
        )


def test_pipeline_metrics_rejects_cross_profile_interaction_id(tmp_path):
    learning_store.init_learning_store(tmp_path / "learning.sqlite3")
    alice = learning_store.upsert_student("alice", "alice.sigaa", "Alice", "student", [])
    bob = learning_store.upsert_student("bob", "bob.sigaa", "Bob", "student", [])
    bob_interaction = learning_store.save_student_interaction(
        student_id="bob",
        profile_id=bob["profile_id"],
        chat_id="chat-1",
        question="Question",
        answer="Answer",
        dok_level=2,
        dok_confidence=0.4,
        theme=None,
        subject="CALCULO_I",
        model="test-model",
        lumia_version="test-version",
        trace_id="trace-bob",
    )

    with pytest.raises(sqlite3.IntegrityError):
        learning_store.save_pipeline_metrics(
            trace_id="trace-cross-profile",
            student_id="alice",
            profile_id=alice["profile_id"],
            chat_id="chat-1",
            subject="CALCULO_I",
            pipeline_times={"total": 0.1},
            tokens={"total_tokens": 1},
            processing_times={},
            status="success",
            model="test-model",
            lumia_version="test-version",
            interaction_id=bob_interaction["interaction_id"],
        )


def test_learning_store_schema_v3_constraints_indexes_and_pragmas(tmp_path):
    db_path = tmp_path / "learning.sqlite3"
    learning_store.init_learning_store(db_path)

    with learning_store._connect() as connection:
        assert connection.execute("PRAGMA foreign_keys").fetchone()[0] == 1
        assert connection.execute("PRAGMA busy_timeout").fetchone()[0] >= 1000
        journal_mode = connection.execute("PRAGMA journal_mode").fetchone()[0].lower()
        assert journal_mode in {"wal", "delete", "truncate", "persist", "memory", "off"}

        interaction_columns = {
            row[1] for row in connection.execute("PRAGMA table_info(student_interactions)")
        }
        assert {
            "dok_source",
            "dok_methodology_version",
            "dok_prompt_version",
            "dok_classifier_model",
            "dok_rationale",
            "interaction_type",
            "interaction_type_confidence",
            "interaction_type_reason",
            "learning_eligible",
        }.issubset(interaction_columns)

        profile_columns = {
            row[1] for row in connection.execute("PRAGMA table_info(student_learning_profiles)")
        }
        assert {
            "source_interaction_count",
            "source_interaction_hash",
            "computed_at",
        }.issubset(profile_columns)

        metric_columns = {
            row[1] for row in connection.execute("PRAGMA table_info(pipeline_metrics)")
        }
        assert {
            "profile_id",
            "stage_statuses_json",
            "classifier_metadata_json",
            "analysis_metadata_json",
        }.issubset(metric_columns)

        expected_named_indexes = {
            "student_interactions": {
                "idx_student_interactions_profile_timestamp": ("profile_id", "timestamp"),
                "idx_student_interactions_profile_type_timestamp": (
                    "profile_id",
                    "interaction_type",
                    "timestamp",
                    "id",
                ),
            },
            "pipeline_metrics": {
                "idx_pipeline_metrics_profile_created_at": ("profile_id", "created_at"),
                "idx_pipeline_metrics_interaction_id": ("interaction_id",),
            },
        }
        for table, expected_indexes in expected_named_indexes.items():
            index_columns = {
                row["name"]: tuple(
                    column["name"]
                    for column in connection.execute(
                        f"PRAGMA index_info({row['name']})"
                    ).fetchall()
                )
                for row in connection.execute(f"PRAGMA index_list({table})").fetchall()
            }
            for index_name, columns in expected_indexes.items():
                assert index_columns[index_name] == columns

        def has_index(table, columns):
            return any(
                tuple(
                    column["name"]
                    for column in connection.execute(
                        f"PRAGMA index_info({row['name']})"
                    ).fetchall()
                )
                == columns
                for row in connection.execute(f"PRAGMA index_list({table})").fetchall()
            )

        assert has_index("student_learning_profiles", ("profile_id",))
        assert has_index("pipeline_metrics", ("trace_id",))
        assert learning_store._is_current_schema(connection)

        connection.execute("DROP INDEX idx_pipeline_metrics_profile_created_at")
        connection.execute(
            "CREATE INDEX idx_pipeline_metrics_profile_created_at "
            "ON pipeline_metrics(created_at, profile_id)"
        )
        assert not learning_store._is_current_schema(connection)

    learning_store.init_learning_store(db_path)
    with learning_store._connect() as connection:
        migrated_index_columns = tuple(
            row["name"]
            for row in connection.execute(
                "PRAGMA index_info(idx_pipeline_metrics_profile_created_at)"
            ).fetchall()
        )
        assert migrated_index_columns == ("profile_id", "created_at")
        assert learning_store._is_current_schema(connection)


def test_init_learning_store_repairs_missing_v3_index_without_remigrating_data(tmp_path):
    db_path = tmp_path / "learning.sqlite3"
    learning_store.init_learning_store(db_path)
    student = learning_store.upsert_student(
        "alice", "alice.sigaa", "Alice", "student", ["CALCULO_I"]
    )
    interaction = learning_store.save_student_interaction(
        student_id="alice",
        profile_id=student["profile_id"],
        chat_id="chat-1",
        question="Question",
        answer="Answer",
        dok_level=3,
        dok_confidence=0.91,
        theme="integrals",
        subject="CALCULO_I",
        model="test-model",
        lumia_version="test-version",
        trace_id="trace-1",
        dok_source="groq",
        dok_methodology_version="dok-v4",
        dok_prompt_version="prompt-v2",
        dok_classifier_model="classifier-v1",
        dok_rationale="Applied DOK analysis",
        interaction_type="academic",
        interaction_type_confidence=0.94,
        interaction_type_reason="Curriculum question",
        learning_eligible=1,
    )
    learning_store.save_student_learning_profile(
        student_id="alice",
        profile_id=student["profile_id"],
        cognitive_profile={"level": "progressing"},
        dok_distribution={"3": 1},
        analysis_version="cognitive-v2",
        model="test-model",
        lumia_version="test-version",
        source_interaction_count=1,
        source_interaction_hash="interaction-hash",
        computed_at=1234.5,
    )

    with learning_store._connect() as connection:
        connection.execute("DROP INDEX idx_student_interactions_profile_type_timestamp")

    learning_store.init_learning_store(db_path)

    with learning_store._connect() as connection:
        preserved_interaction = connection.execute(
            """
            SELECT dok_source, dok_methodology_version, dok_prompt_version,
                   dok_classifier_model, dok_rationale, interaction_type,
                   interaction_type_confidence, interaction_type_reason, learning_eligible
            FROM student_interactions
            WHERE interaction_id = ?
            """,
            (interaction["interaction_id"],),
        ).fetchone()
        assert dict(preserved_interaction) == {
            "dok_source": "groq",
            "dok_methodology_version": "dok-v4",
            "dok_prompt_version": "prompt-v2",
            "dok_classifier_model": "classifier-v1",
            "dok_rationale": "Applied DOK analysis",
            "interaction_type": "academic",
            "interaction_type_confidence": 0.94,
            "interaction_type_reason": "Curriculum question",
            "learning_eligible": 1,
        }
        preserved_profile = connection.execute(
            """
            SELECT source_interaction_count, source_interaction_hash, computed_at
            FROM student_learning_profiles
            WHERE student_id = 'alice'
            """
        ).fetchone()
        assert tuple(preserved_profile) == (1, "interaction-hash", 1234.5)
        assert learning_store._has_index(
            connection,
            "student_interactions",
            ("profile_id", "interaction_type", "timestamp", "id"),
            "idx_student_interactions_profile_type_timestamp",
        )


def test_init_learning_store_upgrades_nullable_v3_identity_links_without_losing_metadata(tmp_path):
    db_path = tmp_path / "learning.sqlite3"
    learning_store.init_learning_store(db_path)
    student = learning_store.upsert_student(
        "alice", "alice.sigaa", "Alice", "student", ["CALCULO_I"]
    )
    interaction = learning_store.save_student_interaction(
        student_id="alice",
        profile_id=student["profile_id"],
        chat_id="chat-1",
        question="Question",
        answer="Answer",
        dok_level=3,
        dok_confidence=0.91,
        theme="integrals",
        subject="CALCULO_I",
        model="test-model",
        lumia_version="test-version",
        trace_id="trace-1",
        dok_source="groq",
        dok_methodology_version="dok-v4",
        dok_prompt_version="prompt-v2",
        dok_classifier_model="classifier-v1",
        dok_rationale="Applied DOK analysis",
        interaction_type="academic",
        interaction_type_confidence=0.94,
        interaction_type_reason="Curriculum question",
        learning_eligible=1,
    )
    learning_store.save_student_learning_profile(
        student_id="alice",
        profile_id=student["profile_id"],
        cognitive_profile={"level": "progressing"},
        dok_distribution={"3": 1},
        analysis_version="cognitive-v2",
        model="test-model",
        lumia_version="test-version",
        source_interaction_count=1,
        source_interaction_hash="interaction-hash",
        computed_at=1234.5,
    )
    learning_store.save_pipeline_metrics(
        trace_id="trace-1",
        student_id="alice",
        profile_id=student["profile_id"],
        chat_id="chat-1",
        subject="CALCULO_I",
        pipeline_times={"total": 1},
        tokens={"total_tokens": 1},
        processing_times={},
        status="success",
        model="test-model",
        lumia_version="test-version",
        interaction_id=interaction["interaction_id"],
        stage_statuses={"dok": "success"},
        classifier_metadata={"dok_source": "groq"},
        analysis_metadata={"profile": "rebuilt"},
    )

    with learning_store._connect() as connection:
        connection.execute("PRAGMA foreign_keys = OFF")
        connection.execute("ALTER TABLE student_interactions RENAME TO student_interactions_strict")
        connection.execute(
            """
            CREATE TABLE student_interactions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                interaction_id TEXT NOT NULL UNIQUE,
                student_id TEXT,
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
                FOREIGN KEY(profile_id, student_id) REFERENCES students(profile_id, student_id)
            )
            """
        )
        connection.execute(
            "INSERT INTO student_interactions SELECT * FROM student_interactions_strict"
        )
        connection.execute("UPDATE student_interactions SET student_id = NULL")
        connection.execute("DROP TABLE student_interactions_strict")
        connection.execute("ALTER TABLE pipeline_metrics RENAME TO pipeline_metrics_strict")
        connection.execute(
            """
            CREATE TABLE pipeline_metrics (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                trace_id TEXT NOT NULL UNIQUE,
                student_id TEXT,
                profile_id TEXT REFERENCES students(profile_id),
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
                FOREIGN KEY(profile_id, student_id) REFERENCES students(profile_id, student_id)
            )
            """
        )
        connection.execute("INSERT INTO pipeline_metrics SELECT * FROM pipeline_metrics_strict")
        connection.execute("UPDATE pipeline_metrics SET student_id = NULL")
        connection.execute("DROP TABLE pipeline_metrics_strict")
        learning_store._repair_current_schema_indexes(connection)
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA foreign_keys = OFF")
        connection.execute("ALTER TABLE student_learning_profiles RENAME TO student_learning_profiles_strict")
        connection.execute(
            """
            CREATE TABLE student_learning_profiles (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                student_id TEXT UNIQUE,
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
            """
        )
        connection.execute(
            "INSERT INTO student_learning_profiles SELECT * FROM student_learning_profiles_strict"
        )
        connection.execute("UPDATE student_learning_profiles SET student_id = NULL")
        connection.execute("DROP TABLE student_learning_profiles_strict")
        learning_store._repair_current_schema_indexes(connection)
        connection.execute("PRAGMA foreign_keys = ON")

    learning_store.init_learning_store(db_path)

    with learning_store._connect() as connection:
        interaction_student_id = next(
            row for row in connection.execute("PRAGMA table_info(student_interactions)")
            if row["name"] == "student_id"
        )
        metrics_student_id = next(
            row for row in connection.execute("PRAGMA table_info(pipeline_metrics)")
            if row["name"] == "student_id"
        )
        profile_student_id = next(
            row for row in connection.execute("PRAGMA table_info(student_learning_profiles)")
            if row["name"] == "student_id"
        )
        assert interaction_student_id["notnull"] == 1
        assert metrics_student_id["notnull"] == 1
        assert profile_student_id["notnull"] == 1
        preserved_interaction = connection.execute(
            """
            SELECT dok_source, dok_methodology_version, dok_prompt_version,
                   dok_classifier_model, dok_rationale, interaction_type,
                   interaction_type_confidence, interaction_type_reason, learning_eligible
            FROM student_interactions
            WHERE interaction_id = ?
            """,
            (interaction["interaction_id"],),
        ).fetchone()
        assert dict(preserved_interaction) == {
            "dok_source": "groq",
            "dok_methodology_version": "dok-v4",
            "dok_prompt_version": "prompt-v2",
            "dok_classifier_model": "classifier-v1",
            "dok_rationale": "Applied DOK analysis",
            "interaction_type": "academic",
            "interaction_type_confidence": 0.94,
            "interaction_type_reason": "Curriculum question",
            "learning_eligible": 1,
        }
        preserved_profile = connection.execute(
            """
            SELECT student_id, source_interaction_count, source_interaction_hash, computed_at
            FROM student_learning_profiles
            WHERE profile_id = ?
            """
            ,
            (student["profile_id"],),
        ).fetchone()
        assert tuple(preserved_profile) == ("alice", 1, "interaction-hash", 1234.5)
        metric_metadata = connection.execute(
            """
            SELECT stage_statuses_json, classifier_metadata_json, analysis_metadata_json
            FROM pipeline_metrics
            WHERE trace_id = 'trace-1'
            """
        ).fetchone()
        assert json.loads(metric_metadata["stage_statuses_json"]) == {"dok": "success"}
        assert json.loads(metric_metadata["classifier_metadata_json"]) == {"dok_source": "groq"}
        assert json.loads(metric_metadata["analysis_metadata_json"]) == {"profile": "rebuilt"}


def test_connect_attempts_wal_journal_mode(tmp_path, monkeypatch):
    db_path = tmp_path / "learning.sqlite3"
    executed_statements = []
    real_connect = sqlite3.connect

    class RecordingConnection:
        def __init__(self, connection):
            object.__setattr__(self, "_connection", connection)

        def __getattr__(self, name):
            return getattr(self._connection, name)

        def __setattr__(self, name, value):
            setattr(self._connection, name, value)

        def execute(self, statement, *args, **kwargs):
            executed_statements.append(statement)
            return self._connection.execute(statement, *args, **kwargs)

    def recording_connect(*args, **kwargs):
        return RecordingConnection(real_connect(*args, **kwargs))

    monkeypatch.setattr(learning_store, "_db_path", db_path)
    monkeypatch.setattr(learning_store.sqlite3, "connect", recording_connect)

    connection = learning_store._connect()
    try:
        journal_mode = connection.execute("PRAGMA journal_mode").fetchone()[0].lower()
    finally:
        connection.close()

    assert "PRAGMA journal_mode = WAL" in executed_statements
    assert journal_mode in {"wal", "delete", "truncate", "persist", "memory", "off"}


def test_learning_store_rejects_invalid_dok_confidence_type_and_status_direct_sql(tmp_path):
    learning_store.init_learning_store(tmp_path / "learning.sqlite3")
    student = learning_store.upsert_student(
        "alice", "alice.sigaa", "Alice", "student", ["CALCULO_I"]
    )

    with learning_store._connect() as connection:
        with pytest.raises(sqlite3.IntegrityError):
            connection.execute(
                """
                INSERT INTO student_interactions
                    (interaction_id, student_id, profile_id, chat_id, question, answer, dok_level,
                     dok_confidence, dok_source, dok_methodology_version, dok_rationale,
                     interaction_type, interaction_type_confidence, learning_eligible, timestamp)
                VALUES ('i1', 'alice', ?, 'chat', 'q', 'a', 5, 0.5, 'heuristic', 'v', 'r',
                        'academic', 1.0, 1, 1.0)
                """,
                (student["profile_id"],),
            )
        with pytest.raises(sqlite3.IntegrityError):
            connection.execute(
                """
                INSERT INTO student_interactions
                    (interaction_id, student_id, profile_id, chat_id, question, answer, dok_level,
                     dok_confidence, dok_source, dok_methodology_version, dok_rationale,
                     interaction_type, interaction_type_confidence, learning_eligible, timestamp)
                VALUES ('i2', 'alice', ?, 'chat', 'q', 'a', 2, 1.5, 'heuristic', 'v', 'r',
                        'academic', 1.0, 1, 1.0)
                """,
                (student["profile_id"],),
            )
        with pytest.raises(sqlite3.IntegrityError):
            connection.execute(
                """
                INSERT INTO pipeline_metrics
                    (trace_id, student_id, profile_id, pipeline_times_json, tokens_json,
                     processing_times_json, status, created_at)
                VALUES ('t1', 'alice', ?, '{}', '{}', '{}', 'unknown', 1.0)
                """,
                (student["profile_id"],),
            )


def test_learning_store_rejects_profile_user_mismatch_when_student_id_is_present(tmp_path):
    learning_store.init_learning_store(tmp_path / "learning.sqlite3")
    alice = learning_store.upsert_student("alice", "alice.sigaa", "Alice", "student", [])
    learning_store.upsert_student("bob", "bob.sigaa", "Bob", "student", [])

    with pytest.raises(sqlite3.IntegrityError):
        learning_store.save_student_interaction(
            student_id="bob",
            profile_id=alice["profile_id"],
            chat_id="chat-1",
            question="Question",
            answer="Answer",
            dok_level=2,
            dok_confidence=0.4,
            theme=None,
            subject="CALCULO_I",
            model="test-model",
            lumia_version="test-version",
            trace_id="trace-1",
        )


def test_learning_store_rejects_null_student_id_identity_bypass_direct_sql(tmp_path):
    learning_store.init_learning_store(tmp_path / "learning.sqlite3")
    student = learning_store.upsert_student("alice", "alice.sigaa", "Alice", "student", [])

    with learning_store._connect() as connection:
        with pytest.raises(sqlite3.IntegrityError):
            connection.execute(
                """
                INSERT INTO student_interactions
                    (interaction_id, student_id, profile_id, chat_id, question, answer,
                     dok_level, dok_confidence, dok_source, dok_methodology_version,
                     dok_rationale, interaction_type, interaction_type_confidence,
                     learning_eligible, timestamp)
                VALUES ('null-student-interaction', NULL, ?, 'chat', 'q', 'a',
                        2, 0.5, 'heuristic', 'v', 'r', 'academic', 1.0, 1, 1.0)
                """,
                (student["profile_id"],),
            )
        with pytest.raises(sqlite3.IntegrityError):
            connection.execute(
                """
                INSERT INTO pipeline_metrics
                    (trace_id, student_id, profile_id, pipeline_times_json,
                     tokens_json, processing_times_json, status, created_at)
                VALUES ('null-student-metric', NULL, ?, '{}', '{}', '{}', 'success', 1.0)
                """,
                (student["profile_id"],),
            )
