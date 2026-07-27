from fastapi.testclient import TestClient

from app.main import app
from app.security import create_token
from app.services import learning_store


def _bearer(user_id: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {create_token(user_id)}"}


def _seed(tmp_path):
    learning_store.init_learning_store(tmp_path / "learning.sqlite3")
    student = learning_store.upsert_student(
        "lucasllira87",
        "lucasllira87",
        "Lucas",
        "student",
        ["MODELAGEM_DE_DADOS"],
    )
    learning_store.save_student_interaction(
        student_id="lucasllira87",
        profile_id=student["profile_id"],
        chat_id="chat",
        question="O que e entidade?",
        answer="Resposta",
        dok_level=1,
        dok_confidence=0.8,
        theme="Entidades",
        subject="MODELAGEM_DE_DADOS",
        model="test-model",
        lumia_version="test-version",
        trace_id="trace-1",
        timestamp=1000,
        interaction_type="academic",
        learning_eligible=True,
    )
    return student


def test_student_cannot_access_analytics(monkeypatch, tmp_path):
    _seed(tmp_path)
    monkeypatch.setattr(
        "app.services.professor_service.is_professor_of",
        lambda user_id, subject=None: False,
    )

    response = TestClient(app).get("/analytics/dashboard", headers=_bearer("lucasllira87"))

    assert response.status_code == 403


def test_teacher_dashboard_is_restricted_to_canonical_subject(monkeypatch, tmp_path):
    _seed(tmp_path)
    monkeypatch.setattr(
        "app.services.professor_service.is_professor_of",
        lambda user_id, subject=None: user_id == "dorgival.netto",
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
    monkeypatch.setattr("app.services.learning_analytics_service.time.time", lambda: 1001.0)

    response = TestClient(app).get("/analytics/dashboard", headers=_bearer("dorgival.netto"))

    assert response.status_code == 200
    body = response.json()
    assert body["subjects"][0]["subject_key"] == "MODELAGEM_DE_DADOS"
    assert body["totals"]["academic_interactions"] == 1


def test_teacher_report_endpoint_returns_profile_report(monkeypatch, tmp_path):
    student = _seed(tmp_path)
    monkeypatch.setattr(
        "app.services.professor_service.is_professor_of",
        lambda user_id, subject=None: user_id == "dorgival.netto",
    )
    monkeypatch.setattr(
        "app.services.professor_service.get_professor_subject_refs",
        lambda user_id: [{"raw_subject": "MODELAGEM_DE_DADOS", "subject_key": "MODELAGEM_DE_DADOS", "display_name": "Modelagem De Dados", "sigaa_code": None, "class_section": None}],
    )
    monkeypatch.setattr("app.services.learning_analytics_service.time.time", lambda: 1001.0)
    monkeypatch.setattr(
        "app.services.pedagogical_summary_service.generate_pedagogical_summary",
        lambda report_data: {
            "summary_text": "Resumo pedagogico",
            "summary_model": "test-model",
            "summary_prompt_version": "pedagogical_summary_prompt_v1",
            "summary_prompt_hash": "prompt-hash",
            "status": "success",
            "error_message": None,
        },
    )

    response = TestClient(app).get(
        f"/analytics/subjects/MODELAGEM_DE_DADOS/students/{student['profile_id']}/report",
        headers=_bearer("dorgival.netto"),
    )

    assert response.status_code == 200
    body = response.json()
    assert body["student"]["profile_id"] == student["profile_id"]
    assert body["summary"]["summary_text"] == "Resumo pedagogico"


def test_authorized_teacher_gets_bad_request_for_invalid_subject_path_component(monkeypatch, tmp_path):
    _seed(tmp_path)
    monkeypatch.setattr(
        "app.services.professor_service.is_professor_of",
        lambda user_id, subject=None: user_id == "dorgival.netto",
    )

    response = TestClient(app).get(
        "/analytics/subjects/INVALID%21",
        headers=_bearer("dorgival.netto"),
    )

    assert response.status_code == 400


def test_analytics_rejects_bare_x_user_id_even_for_known_professor(monkeypatch, tmp_path):
    _seed(tmp_path)
    monkeypatch.setattr(
        "app.services.professor_service.is_professor_of",
        lambda user_id, subject=None: user_id == "dorgival.netto",
    )

    response = TestClient(app).get(
        "/analytics/dashboard",
        headers={"X-User-Id": "dorgival.netto"},
    )

    assert response.status_code == 403


def test_persisted_teacher_role_and_enrollment_allow_jwt_analytics_access(monkeypatch, tmp_path):
    _seed(tmp_path)
    learning_store.upsert_student("docente", "docente", "Docente", "teacher", [])
    teacher_dir = tmp_path / "docente"
    teacher_dir.mkdir()
    (teacher_dir / "_enrolled.json").write_text(
        '{"subjects": ["8103169_-_MODELAGEM_DE_DADOS_-_T02"]}',
        encoding="utf-8",
    )
    monkeypatch.setattr("app.services.professor_service.DATA_DIR", tmp_path)
    monkeypatch.setattr("app.services.professor_service._PROFESSOR_SUBJECTS_CACHE", {})
    monkeypatch.setattr("app.services.professor_service._PROFESSOR_JSON_PATH", tmp_path / "professor_subjects.json")
    monkeypatch.setattr("app.services.learning_analytics_service.time.time", lambda: 1001.0)

    response = TestClient(app).get("/analytics/dashboard", headers=_bearer("docente"))

    assert response.status_code == 200
    assert response.json()["totals"]["academic_interactions"] == 1
