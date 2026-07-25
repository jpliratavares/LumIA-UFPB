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
