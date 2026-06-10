import json

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from pathlib import Path

from app import security
from app.services import rag_service
from app.services.subject_service import list_subject_records, save_user_profile
from app.routes import chat as chat_routes
from app.main import app


def test_admin_or_uploader_allows_professor(monkeypatch):
    monkeypatch.setattr(security, "decode_token", lambda token: "docente.teste")

    def fake_is_professor_of(user_id, subject=None):
        return user_id == "docente.teste"

    monkeypatch.setattr(
        "app.services.professor_service.is_professor_of",
        fake_is_professor_of,
    )

    assert security.require_admin_or_uploader(authorization="Bearer token") is True


def test_admin_or_uploader_rejects_regular_student(monkeypatch):
    monkeypatch.setattr(security, "decode_token", lambda token: "aluno.teste")
    monkeypatch.setattr(
        "app.services.professor_service.is_professor_of",
        lambda user_id, subject=None: False,
    )

    with pytest.raises(HTTPException) as exc:
        security.require_admin_or_uploader(authorization="Bearer token")

    assert exc.value.status_code == 403


def test_user_me_keeps_sigaa_role_without_platform_admin(monkeypatch, tmp_path):
    monkeypatch.setattr("app.services.subject_service.DATA_DIR", tmp_path)
    save_user_profile("joao.tavares", "student", "João Tavares")

    client = TestClient(app)
    response = client.get("/api/user/me", headers={"X-User-Id": "joao.tavares"})
    assert response.status_code == 200
    payload = response.json()
    assert payload["role"] == "student"
    assert payload["is_platform_admin"] is False
    assert payload["can_manage_platform"] is False


def test_user_me_student_is_discente_not_teacher(monkeypatch, tmp_path):
    monkeypatch.setattr("app.services.subject_service.DATA_DIR", tmp_path)
    save_user_profile("aluno.sigaa", "student", "Aluno SIGAA", portal_type="student")

    client = TestClient(app)
    response = client.get("/api/user/me", headers={"X-User-Id": "aluno.sigaa"})
    assert response.status_code == 200
    payload = response.json()
    assert payload["role"] == "student"
    assert payload["is_platform_admin"] is False
    assert payload["can_manage_platform"] is False


def test_user_me_student_is_discente_not_admin(monkeypatch, tmp_path):
    monkeypatch.setattr("app.services.subject_service.DATA_DIR", tmp_path)
    save_user_profile("aluno1", "student", "Aluno Teste")

    client = TestClient(app)
    response = client.get("/api/user/me", headers={"X-User-Id": "aluno1"})
    assert response.status_code == 200
    payload = response.json()
    assert payload["role"] == "student"
    assert payload["is_platform_admin"] is False


def test_user_me_teacher_is_docente(monkeypatch, tmp_path):
    monkeypatch.setattr("app.services.subject_service.DATA_DIR", tmp_path)
    save_user_profile("docente1", "teacher", "Docente Teste")

    client = TestClient(app)
    response = client.get("/api/user/me", headers={"X-User-Id": "docente1"})
    assert response.status_code == 200
    payload = response.json()
    assert payload["role"] == "teacher"
    assert payload["is_platform_admin"] is False


def _write_enrolled(user_dir: Path, subjects: list[dict]) -> None:
    user_dir.mkdir(parents=True, exist_ok=True)
    (user_dir / "_enrolled.json").write_text(
        json.dumps({"subjects": subjects}, ensure_ascii=False),
        encoding="utf-8",
    )


def test_subjects_all_subjects_forbidden_for_student(monkeypatch, tmp_path):
    monkeypatch.setattr("app.services.subject_service.DATA_DIR", tmp_path)
    save_user_profile("aluno1", "student", "Aluno Teste")
    _write_enrolled(
        tmp_path / "aluno1",
        [{"id": "CALCULO_I", "name": "CALCULO I", "raw": "CALCULO I"}],
    )

    client = TestClient(app)
    response = client.get("/subjects?all_subjects=true", headers={"X-User-Id": "aluno1"})
    assert response.status_code == 403


def test_list_subjects_uses_enrolled_json(monkeypatch, tmp_path):
    user_dir = tmp_path / "aluno1"
    user_dir.mkdir(parents=True)
    (user_dir / "8103151_MODELAGEM_DE_DADOS").mkdir()
    (user_dir / "_enrolled.json").write_text(
        json.dumps(
            {
                "subjects": [
                    {
                        "id": "8103151_MODELAGEM_DE_DADOS",
                        "name": "MODELAGEM DE DADOS",
                        "raw": "8103151 - MODELAGEM DE DADOS - T01",
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(rag_service, "DATA_DIR", tmp_path)
    monkeypatch.setattr("app.services.subject_service.DATA_DIR", tmp_path)

    records = list_subject_records("aluno1")
    assert len(records) == 1
    assert records[0]["id"] == "8103151_MODELAGEM_DE_DADOS"
    assert records[0]["name"] == "MODELAGEM DE DADOS"
    assert rag_service.list_subjects("aluno1") == ["8103151_MODELAGEM_DE_DADOS"]


def test_student_only_sees_enrolled_not_extra_folders(monkeypatch, tmp_path):
    user_dir = tmp_path / "aluno1"
    (user_dir / "CALCULO_I").mkdir(parents=True)
    (user_dir / "ALGEBRA_LINEAR").mkdir(parents=True)
    (tmp_path / "shared" / "ALGEBRA_LINEAR").mkdir(parents=True)
    save_user_profile("aluno1", "student", "Aluno Teste")
    _write_enrolled(
        user_dir,
        [
            {
                "id": "CALCULO_I",
                "name": "CALCULO I",
                "raw": "CALCULO I",
            }
        ],
    )

    monkeypatch.setattr(rag_service, "DATA_DIR", tmp_path)
    monkeypatch.setattr("app.services.subject_service.DATA_DIR", tmp_path)

    records = list_subject_records("aluno1")
    assert len(records) == 1
    assert records[0]["id"] == "CALCULO_I"
    assert rag_service.list_subjects("aluno1") == ["CALCULO_I"]


def test_student_without_enrolled_sees_no_subjects(monkeypatch, tmp_path):
    user_dir = tmp_path / "aluno1"
    (user_dir / "CALCULO_I").mkdir(parents=True)
    save_user_profile("aluno1", "student", "Aluno Teste")

    monkeypatch.setattr(rag_service, "DATA_DIR", tmp_path)
    monkeypatch.setattr("app.services.subject_service.DATA_DIR", tmp_path)

    assert list_subject_records("aluno1") == []
    assert rag_service.list_subjects("aluno1") == []


def test_subject_access_control_student_vs_admin(monkeypatch, tmp_path):
    # Setup directories
    (tmp_path / "aluno1" / "CALCULO_I").mkdir(parents=True)
    (tmp_path / "aluno1" / "INTRODUCAO_A_PROGRAMACAO").mkdir(parents=True)
    (tmp_path / "aluno2" / "MATEMATICA_DISCRETA").mkdir(parents=True)
    (tmp_path / "shared" / "ALGEBRA_LINEAR").mkdir(parents=True)
    save_user_profile("aluno1", "student", "Aluno 1")
    _write_enrolled(
        tmp_path / "aluno1",
        [
            {"id": "CALCULO_I", "name": "CALCULO I", "raw": "CALCULO I"},
            {
                "id": "INTRODUCAO_A_PROGRAMACAO",
                "name": "INTRODUCAO A PROGRAMACAO",
                "raw": "INTRODUCAO A PROGRAMACAO",
            },
        ],
    )

    # Monkeypatch DATA_DIR
    monkeypatch.setattr(rag_service, "DATA_DIR", tmp_path)
    monkeypatch.setattr("app.services.subject_service.DATA_DIR", tmp_path)

    # Test list_subjects for student
    subjects_student = rag_service.list_subjects("aluno1")
    assert subjects_student == ["CALCULO_I", "INTRODUCAO_A_PROGRAMACAO"]

    monkeypatch.setattr("app.services.rbac_service.ENABLE_MASTER_ADMIN", True)
    # Admin master (ADMIN_USER=admin) vê todas as matérias do sistema
    subjects_admin = rag_service.list_subjects("admin")
    assert "ALGEBRA_LINEAR" in subjects_admin
    assert "CALCULO_I" in subjects_admin
    assert "INTRODUCAO_A_PROGRAMACAO" in subjects_admin
    assert "MATEMATICA_DISCRETA" in subjects_admin


def test_subject_files_endpoint_enforces_permissions(monkeypatch, tmp_path):
    (tmp_path / "aluno1" / "CALCULO_I").mkdir(parents=True)
    (tmp_path / "shared" / "ALGEBRA_LINEAR").mkdir(parents=True)
    save_user_profile("aluno1", "student", "Aluno Teste")
    _write_enrolled(
        tmp_path / "aluno1",
        [{"id": "CALCULO_I", "name": "CALCULO I", "raw": "CALCULO I"}],
    )
    
    # Mocking DATA_DIR and files service target
    monkeypatch.setattr(rag_service, "DATA_DIR", tmp_path)
    monkeypatch.setattr("app.services.subject_service.DATA_DIR", tmp_path)
    monkeypatch.setattr("app.services.materials_service.DATA_DIR", tmp_path)

    client = TestClient(app)

    # Student requests enrolled subject -> success (200)
    response = client.get("/subjects/CALCULO_I/files", headers={"X-User-Id": "aluno1"})
    assert response.status_code == 200

    # Student requests non-enrolled subject -> forbidden (403)
    response = client.get("/subjects/ALGEBRA_LINEAR/files", headers={"X-User-Id": "aluno1"})
    assert response.status_code == 403

    # Admin master (com ENABLE_MASTER_ADMIN) pode acessar qualquer matéria
    monkeypatch.setattr("app.services.rbac_service.ENABLE_MASTER_ADMIN", True)
    response = client.get("/subjects/ALGEBRA_LINEAR/files", headers={"X-User-Id": "admin"})
    assert response.status_code == 200


def test_chat_message_endpoint_enforces_permissions(monkeypatch, tmp_path):
    # Setup directories
    (tmp_path / "aluno1" / "CALCULO_I").mkdir(parents=True)
    (tmp_path / "shared" / "ALGEBRA_LINEAR").mkdir(parents=True)
    save_user_profile("aluno1", "student", "Aluno Teste")
    _write_enrolled(
        tmp_path / "aluno1",
        [{"id": "CALCULO_I", "name": "CALCULO I", "raw": "CALCULO I"}],
    )

    # Mocking DATA_DIR
    monkeypatch.setattr(rag_service, "DATA_DIR", tmp_path)
    monkeypatch.setattr("app.services.subject_service.DATA_DIR", tmp_path)

    # Mock get_chat and set_chat to bypass disk read/write for chat metadata
    fake_chats = {
        "chat_calculo": {"subject": "CALCULO_I", "messages": []},
        "chat_algebra": {"subject": "ALGEBRA_LINEAR", "messages": []}
    }
    monkeypatch.setattr(chat_routes, "get_chat", lambda uid, cid: fake_chats.get(cid))
    monkeypatch.setattr(chat_routes, "set_chat", lambda uid, cid, subj, msgs: None)
    async def fake_classify(msg, subject=None):
        return "quick", ""

    monkeypatch.setattr("app.routes.chat.classify_prompt", fake_classify)
    
    async def fake_answer(*args, **kwargs):
        return "fake answer", "log", "model"
    monkeypatch.setattr("app.routes.chat.answer_with_groq", fake_answer)

    client = TestClient(app)

    # Student sends message to chat of enrolled subject -> success (200)
    response = client.post("/chat/chat_calculo/message", json={"message": "Olá"}, headers={"X-User-Id": "aluno1"})
    assert response.status_code == 200

    # Student sends message to chat of non-enrolled subject -> forbidden (403)
    response = client.post("/chat/chat_algebra/message", json={"message": "Olá"}, headers={"X-User-Id": "aluno1"})
    assert response.status_code == 403

    # Admin master (com ENABLE_MASTER_ADMIN) pode enviar mensagem em qualquer matéria
    monkeypatch.setattr("app.services.rbac_service.ENABLE_MASTER_ADMIN", True)
    response = client.post("/chat/chat_algebra/message", json={"message": "Olá"}, headers={"X-User-Id": "admin"})
    assert response.status_code == 200
