import json
import sqlite3

from app.services import learning_store


def _student(tmp_path):
    learning_store.init_learning_store(tmp_path / "learning.sqlite3")
    return learning_store.upsert_student(
        student_id="lucasllira87",
        sigaa_user_id="lucasllira87",
        name="Lucas",
        role="student",
        subjects=["MODELAGEM_DE_DADOS"],
    )


def test_report_cache_table_is_created_with_foreign_key(tmp_path):
    db_path = tmp_path / "learning.sqlite3"
    learning_store.init_learning_store(db_path)

    with sqlite3.connect(db_path) as connection:
        tables = {
            row[0]
            for row in connection.execute("select name from sqlite_master where type = 'table'")
        }
        fks = connection.execute("PRAGMA foreign_key_list(pedagogical_report_cache)").fetchall()

    assert "pedagogical_report_cache" in tables
    assert any(row[2] == "students" for row in fks)


def test_report_cache_round_trips_by_evidence_hash(tmp_path):
    student = _student(tmp_path)

    saved = learning_store.save_pedagogical_report_cache(
        profile_id=student["profile_id"],
        student_id=student["student_id"],
        subject_key="MODELAGEM_DE_DADOS",
        display_name="Modelagem De Dados",
        period_start=100.0,
        period_end=200.0,
        analytics_version="pedagogical_analytics_v1",
        source_interaction_count=2,
        source_interaction_hash="hash-a",
        report={"dok_distribution": {"1": 1, "2": 1}},
        summary_text="Aluno apresenta progresso em aplicacao.",
        summary_model="test-model",
        summary_prompt_version="pedagogical_summary_prompt_v1",
        summary_prompt_hash="prompt-hash",
        trace_id="trace-report",
        status="success",
    )
    cached = learning_store.get_pedagogical_report_cache(
        profile_id=student["profile_id"],
        subject_key="MODELAGEM_DE_DADOS",
        period_start=100.0,
        period_end=200.0,
        analytics_version="pedagogical_analytics_v1",
        source_interaction_hash="hash-a",
    )

    assert cached["report_id"] == saved["report_id"]
    assert json.loads(cached["report_json"])["dok_distribution"] == {"1": 1, "2": 1}
    assert cached["summary_text"] == "Aluno apresenta progresso em aplicacao."


def test_report_cache_upserts_full_period_entries_with_null_bounds(tmp_path):
    student = _student(tmp_path)
    save_args = {
        "profile_id": student["profile_id"],
        "student_id": student["student_id"],
        "subject_key": "MODELAGEM_DE_DADOS",
        "display_name": "Modelagem De Dados",
        "period_start": None,
        "period_end": None,
        "analytics_version": "pedagogical_analytics_v1",
        "source_interaction_count": 2,
        "source_interaction_hash": "full-period-hash",
        "report": {"dok_distribution": {"1": 2}},
        "summary_text": "Resumo inicial.",
        "summary_model": "test-model",
        "summary_prompt_version": "pedagogical_summary_prompt_v1",
        "summary_prompt_hash": "prompt-hash",
        "trace_id": "trace-initial",
        "status": "success",
    }
    first = learning_store.save_pedagogical_report_cache(**save_args)
    second = learning_store.save_pedagogical_report_cache(
        **(save_args | {"report": {"dok_distribution": {"2": 2}}, "summary_text": "Resumo atualizado."})
    )

    with sqlite3.connect(tmp_path / "learning.sqlite3") as connection:
        row_count = connection.execute(
            "SELECT COUNT(*) FROM pedagogical_report_cache"
        ).fetchone()[0]

    assert second["report_id"] == first["report_id"]
    assert second["summary_text"] == "Resumo atualizado."
    assert json.loads(second["report_json"])["dok_distribution"] == {"2": 2}
    assert row_count == 1


def test_report_cache_rejects_orphan_profile(tmp_path):
    learning_store.init_learning_store(tmp_path / "learning.sqlite3")

    try:
        learning_store.save_pedagogical_report_cache(
            profile_id="missing-profile",
            student_id="missing-student",
            subject_key="MODELAGEM_DE_DADOS",
            display_name="Modelagem De Dados",
            period_start=None,
            period_end=None,
            analytics_version="pedagogical_analytics_v1",
            source_interaction_count=0,
            source_interaction_hash="empty",
            report={},
            summary_text=None,
            summary_model=None,
            summary_prompt_version=None,
            summary_prompt_hash=None,
            trace_id=None,
            status="success",
        )
    except sqlite3.IntegrityError:
        return

    raise AssertionError("expected FK violation for orphan report cache row")
