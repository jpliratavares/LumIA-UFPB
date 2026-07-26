import json
import sqlite3

from app.services import learning_store
from app.services.learning_analytics_service import LearningAnalyticsService


def _seed_student(student_id, name, subject, dok_rows):
    student = learning_store.upsert_student(student_id, student_id, name, "student", [subject])
    for index, row in enumerate(dok_rows):
        learning_store.save_student_interaction(
            student_id=student_id,
            profile_id=student["profile_id"],
            chat_id="chat",
            question=row["question"],
            answer="Resposta",
            dok_level=row["dok"],
            dok_confidence=row["confidence"],
            theme=row["theme"],
            subject=subject,
            model="test-model",
            lumia_version="test-version",
            trace_id=f"{student_id}-{index}",
            timestamp=1000.0 + index,
            interaction_type="academic",
            learning_eligible=True,
        )
    return student


def test_dashboard_uses_teacher_canonical_subject_scope(monkeypatch, tmp_path):
    learning_store.init_learning_store(tmp_path / "learning.sqlite3")
    _seed_student(
        "lucasllira87",
        "Lucas",
        "MODELAGEM_DE_DADOS",
        [{"question": "O que e entidade?", "dok": 1, "confidence": 0.8, "theme": "Entidades"}],
    )
    _seed_student(
        "ana",
        "Ana",
        "BANCO_DE_DADOS",
        [{"question": "O que e SQL?", "dok": 1, "confidence": 0.8, "theme": "SQL"}],
    )
    monkeypatch.setattr(
        "app.services.professor_service.get_professor_subject_refs",
        lambda user_id: [{
            "raw_subject": "8103169_-_MODELAGEM_DE_DADOS_-_T02",
            "subject_key": "MODELAGEM_DE_DADOS",
            "display_name": "Modelagem De Dados",
            "sigaa_code": "8103169",
            "class_section": "T02",
        }],
    )
    monkeypatch.setattr("app.services.professor_service.PROFESSOR_DEV_IDS", set())
    monkeypatch.setattr("app.services.learning_analytics_service.time.time", lambda: 1001.0)

    dashboard = LearningAnalyticsService().build_dashboard("dorgival.netto", period_days=30)

    assert [subject["subject_key"] for subject in dashboard["subjects"]] == ["MODELAGEM_DE_DADOS"]
    assert dashboard["totals"]["academic_interactions"] == 1
    assert dashboard["totals"]["students"] == 1


def test_dashboard_scopes_sigaa_teacher_subject_to_matching_section(monkeypatch, tmp_path):
    learning_store.init_learning_store(tmp_path / "learning.sqlite3")
    _seed_student(
        "t01-student",
        "T01 Student",
        "8103169_-_MODELAGEM_DE_DADOS_-_T01",
        [{"question": "T01 question", "dok": 1, "confidence": 0.8, "theme": "T01"}],
    )
    _seed_student(
        "t02-student",
        "T02 Student",
        "8103169_-_MODELAGEM_DE_DADOS_-_T02",
        [{"question": "T02 question", "dok": 2, "confidence": 0.8, "theme": "T02"}],
    )
    _seed_student(
        "simple-student",
        "Simple Student",
        "MODELAGEM_DE_DADOS",
        [{"question": "Simple question", "dok": 3, "confidence": 0.8, "theme": "Simple"}],
    )
    monkeypatch.setattr(
        "app.services.professor_service.get_professor_subject_refs",
        lambda user_id: [{
            "raw_subject": "8103169_-_MODELAGEM_DE_DADOS_-_T02",
            "subject_key": "MODELAGEM_DE_DADOS",
            "display_name": "Modelagem De Dados",
            "sigaa_code": "8103169",
            "class_section": "T02",
        }],
    )
    monkeypatch.setattr("app.services.learning_analytics_service.time.time", lambda: 1002.0)

    dashboard = LearningAnalyticsService().build_dashboard("dorgival.netto", period_days=30)

    assert dashboard["totals"]["academic_interactions"] == 2
    assert dashboard["totals"]["students"] == 2
    assert dashboard["subjects"][0]["dok_distribution"] == {"1": 0, "2": 1, "3": 1, "4": 0}


def test_teacher_can_select_each_sigaa_section_by_subject_ref(monkeypatch, tmp_path):
    learning_store.init_learning_store(tmp_path / "learning.sqlite3")
    _seed_student(
        "t01-student",
        "T01 Student",
        "8103169_-_MODELAGEM_DE_DADOS_-_T01",
        [{"question": "T01 question", "dok": 1, "confidence": 0.8, "theme": "T01"}],
    )
    _seed_student(
        "t02-student",
        "T02 Student",
        "8103169_-_MODELAGEM_DE_DADOS_-_T02",
        [{"question": "T02 question", "dok": 2, "confidence": 0.8, "theme": "T02"}],
    )
    monkeypatch.setattr(
        "app.services.professor_service.get_professor_subject_refs",
        lambda user_id: [
            {
                "raw_subject": "8103169_-_MODELAGEM_DE_DADOS_-_T01",
                "subject_key": "MODELAGEM_DE_DADOS",
                "subject_ref": "MODELAGEM_DE_DADOS--8103169--T01",
                "display_name": "Modelagem De Dados",
                "sigaa_code": "8103169",
                "class_section": "T01",
            },
            {
                "raw_subject": "8103169_-_MODELAGEM_DE_DADOS_-_T02",
                "subject_key": "MODELAGEM_DE_DADOS",
                "subject_ref": "MODELAGEM_DE_DADOS--8103169--T02",
                "display_name": "Modelagem De Dados",
                "sigaa_code": "8103169",
                "class_section": "T02",
            },
        ],
    )
    monkeypatch.setattr("app.services.learning_analytics_service.time.time", lambda: 1001.0)

    service = LearningAnalyticsService()
    dashboard = service.build_dashboard("teacher", period_days=30)
    t01 = service.build_subject_analytics(
        "teacher", "MODELAGEM_DE_DADOS--8103169--T01", period_days=30
    )
    t02 = service.build_subject_analytics(
        "teacher", "MODELAGEM_DE_DADOS--8103169--T02", period_days=30
    )

    assert [subject["subject_ref"] for subject in dashboard["subjects"]] == [
        "MODELAGEM_DE_DADOS--8103169--T01",
        "MODELAGEM_DE_DADOS--8103169--T02",
    ]
    assert t01["subject"]["class_section"] == "T01"
    assert t01["dok_distribution"] == {"1": 1, "2": 0, "3": 0, "4": 0}
    assert t02["subject"]["class_section"] == "T02"
    assert t02["dok_distribution"] == {"1": 0, "2": 1, "3": 0, "4": 0}


def test_student_report_data_is_derived_from_persisted_academic_history(monkeypatch, tmp_path):
    learning_store.init_learning_store(tmp_path / "learning.sqlite3")
    student = _seed_student(
        "lucasllira87",
        "Lucas",
        "MODELAGEM_DE_DADOS",
        [
            {"question": "O que e entidade?", "dok": 1, "confidence": 0.8, "theme": "Entidades"},
            {"question": "Modele um relacionamento N para N", "dok": 3, "confidence": 0.7, "theme": "Relacionamentos"},
        ],
    )
    monkeypatch.setattr(
        "app.services.professor_service.get_professor_subject_refs",
        lambda user_id: [{"raw_subject": "MODELAGEM_DE_DADOS", "subject_key": "MODELAGEM_DE_DADOS", "display_name": "Modelagem De Dados", "sigaa_code": None, "class_section": None}],
    )
    monkeypatch.setattr("app.services.learning_analytics_service.time.time", lambda: 1001.0)

    report = LearningAnalyticsService().build_student_report_data(
        "dorgival.netto",
        "MODELAGEM_DE_DADOS",
        student["profile_id"],
        period_days=30,
    )

    assert report["student"]["profile_id"] == student["profile_id"]
    assert report["subject"]["subject_key"] == "MODELAGEM_DE_DADOS"
    assert report["evidence"]["source_interaction_count"] == 2
    assert report["dok_distribution"] == {"1": 1, "2": 0, "3": 1, "4": 0}
    assert report["dok_percentages"] == {"1": 50.0, "2": 0.0, "3": 50.0, "4": 0.0}
    assert report["dominant_dok_level"] == 3
    assert report["cognitive_progression"]["label"] == "insufficient_data"
    assert report["dok_trend"][-1]["dok_level"] == 3
    assert report["themes"][0]["theme"] in {"Entidades", "Relacionamentos"}
    assert report["themes"][0]["last_access_at"] is not None
    assert report["themes"][0]["dok_percentages"]
    assert report["activity_metrics"] == {
        "interaction_count": 2,
        "frequency_per_week": 0.47,
        "average_interval_hours": 0.0,
        "last_activity_at": 1001.0,
    }
    assert report["cognitive_profile"]["total_interactions"] == 2
    assert report["alerts"]


def test_student_report_rejects_subject_outside_teacher_scope(monkeypatch, tmp_path):
    learning_store.init_learning_store(tmp_path / "learning.sqlite3")
    student = _seed_student(
        "ana",
        "Ana",
        "BANCO_DE_DADOS",
        [{"question": "O que e SQL?", "dok": 1, "confidence": 0.8, "theme": "SQL"}],
    )
    monkeypatch.setattr(
        "app.services.professor_service.get_professor_subject_refs",
        lambda user_id: [{"raw_subject": "MODELAGEM_DE_DADOS", "subject_key": "MODELAGEM_DE_DADOS", "display_name": "Modelagem De Dados", "sigaa_code": None, "class_section": None}],
    )

    try:
        LearningAnalyticsService().build_student_report_data(
            "dorgival.netto",
            "BANCO_DE_DADOS",
            student["profile_id"],
        )
    except PermissionError:
        return

    raise AssertionError("expected PermissionError for unauthorized subject")


def test_build_student_report_uses_cache_when_evidence_hash_matches_across_clock_changes(monkeypatch, tmp_path):
    learning_store.init_learning_store(tmp_path / "learning.sqlite3")
    student = _seed_student(
        "lucasllira87",
        "Lucas",
        "MODELAGEM_DE_DADOS",
        [{"question": "O que e entidade?", "dok": 1, "confidence": 0.8, "theme": "Entidades"}],
    )
    monkeypatch.setattr(
        "app.services.professor_service.get_professor_subject_refs",
        lambda user_id: [{"raw_subject": "MODELAGEM_DE_DADOS", "subject_key": "MODELAGEM_DE_DADOS", "display_name": "Modelagem De Dados", "sigaa_code": None, "class_section": None}],
    )
    times = iter([1001.0, 1001.0, 1001.0, 1002.0, 1002.0, 1002.0])
    monkeypatch.setattr("app.services.learning_analytics_service.time.time", lambda: next(times))
    calls = []
    monkeypatch.setattr(
        "app.services.pedagogical_summary_service.generate_pedagogical_summary",
        lambda report_data: calls.append(report_data) or {
            "summary_text": "Resumo gerado",
            "summary_model": "test-model",
            "summary_prompt_version": "pedagogical_summary_prompt_v1",
            "summary_prompt_hash": "prompt-hash",
            "status": "success",
            "error_message": None,
        },
    )

    service = LearningAnalyticsService()
    first = service.build_student_report("dorgival.netto", "MODELAGEM_DE_DADOS", student["profile_id"])
    second = service.build_student_report("dorgival.netto", "MODELAGEM_DE_DADOS", student["profile_id"])

    assert first["cache_status"] == "miss"
    assert second["cache_status"] == "hit"
    assert second["summary"]["summary_text"] == "Resumo gerado"
    assert len(calls) == 1


def test_force_rebuild_bypasses_valid_report_cache(monkeypatch, tmp_path):
    learning_store.init_learning_store(tmp_path / "learning.sqlite3")
    student = _seed_student(
        "lucasllira87",
        "Lucas",
        "MODELAGEM_DE_DADOS",
        [{"question": "O que e entidade?", "dok": 1, "confidence": 0.8, "theme": "Entidades"}],
    )
    monkeypatch.setattr(
        "app.services.professor_service.get_professor_subject_refs",
        lambda user_id: [{"raw_subject": "MODELAGEM_DE_DADOS", "subject_key": "MODELAGEM_DE_DADOS", "display_name": "Modelagem De Dados", "sigaa_code": None, "class_section": None}],
    )
    monkeypatch.setattr("app.services.learning_analytics_service.time.time", lambda: 1001.0)
    calls = []
    monkeypatch.setattr(
        "app.services.pedagogical_summary_service.generate_pedagogical_summary",
        lambda report_data: calls.append(report_data) or {
            "summary_text": f"Resumo {len(calls)}",
            "summary_model": "test-model",
            "summary_prompt_version": "pedagogical_summary_prompt_v1",
            "summary_prompt_hash": "prompt-hash",
            "status": "success",
            "error_message": None,
        },
    )

    service = LearningAnalyticsService()
    service.build_student_report("dorgival.netto", "MODELAGEM_DE_DADOS", student["profile_id"])
    rebuilt = service.build_student_report(
        "dorgival.netto",
        "MODELAGEM_DE_DADOS",
        student["profile_id"],
        force_rebuild=True,
    )

    assert rebuilt["cache_status"] == "rebuilt"
    assert rebuilt["summary"]["summary_text"] == "Resumo 2"
    assert len(calls) == 2


def test_build_student_report_caches_identical_evidence_by_requested_period(monkeypatch, tmp_path):
    db_path = tmp_path / "learning.sqlite3"
    learning_store.init_learning_store(db_path)
    student = _seed_student(
        "lucasllira87",
        "Lucas",
        "MODELAGEM_DE_DADOS",
        [{"question": "O que e entidade?", "dok": 1, "confidence": 0.8, "theme": "Entidades"}],
    )
    monkeypatch.setattr(
        "app.services.professor_service.get_professor_subject_refs",
        lambda user_id: [{"raw_subject": "MODELAGEM_DE_DADOS", "subject_key": "MODELAGEM_DE_DADOS", "display_name": "Modelagem De Dados", "sigaa_code": None, "class_section": None}],
    )
    monkeypatch.setattr("app.services.learning_analytics_service.time.time", lambda: 1001.0)
    calls = []
    monkeypatch.setattr(
        "app.services.pedagogical_summary_service.generate_pedagogical_summary",
        lambda report_data: calls.append(report_data) or {
            "summary_text": f"Resumo de {report_data['period_days']} dias",
            "summary_model": "test-model",
            "summary_prompt_version": "pedagogical_summary_prompt_v1",
            "summary_prompt_hash": "prompt-hash",
            "status": "success",
            "error_message": None,
        },
    )

    service = LearningAnalyticsService()
    seven_days = service.build_student_report(
        "dorgival.netto", "MODELAGEM_DE_DADOS", student["profile_id"], period_days=7
    )
    thirty_days = service.build_student_report(
        "dorgival.netto", "MODELAGEM_DE_DADOS", student["profile_id"], period_days=30
    )
    repeated_seven_days = service.build_student_report(
        "dorgival.netto", "MODELAGEM_DE_DADOS", student["profile_id"], period_days=7
    )

    with sqlite3.connect(db_path) as connection:
        cache_entries = connection.execute("SELECT COUNT(*) FROM pedagogical_report_cache").fetchone()[0]

    assert seven_days["cache_status"] == "miss"
    assert thirty_days["cache_status"] == "miss"
    assert seven_days["summary"]["summary_text"] == "Resumo de 7 dias"
    assert thirty_days["summary"]["summary_text"] == "Resumo de 30 dias"
    assert repeated_seven_days["cache_status"] == "hit"
    assert repeated_seven_days["summary"]["summary_text"] == "Resumo de 7 dias"
    assert len(calls) == 2
    assert cache_entries == 2
