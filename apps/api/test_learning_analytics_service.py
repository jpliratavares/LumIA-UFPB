import json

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
    assert report["dok_trend"][-1]["dok_level"] == 3
    assert report["themes"][0]["theme"] in {"Entidades", "Relacionamentos"}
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
