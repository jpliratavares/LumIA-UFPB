import json

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app import security
from app.services import rag_service
from app.services.dok_service import DOKClassification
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


def test_list_subjects_uses_enrolled_json(monkeypatch, tmp_path):
    user_dir = tmp_path / "aluno1"
    user_dir.mkdir(parents=True)
    (user_dir / "OUTRA_MATERIA").mkdir()
    (user_dir / "_enrolled.json").write_text(
        json.dumps({"subjects": ["CALCULO_I", "INTRODUCAO_A_PROGRAMACAO"]}),
        encoding="utf-8",
    )
    monkeypatch.setattr(rag_service, "DATA_DIR", tmp_path)

    assert rag_service.list_subjects("aluno1") == ["CALCULO_I", "INTRODUCAO_A_PROGRAMACAO"]


def test_subject_access_control_student_vs_admin(monkeypatch, tmp_path):
    # Setup directories
    (tmp_path / "aluno1" / "CALCULO_I").mkdir(parents=True)
    (tmp_path / "aluno1" / "INTRODUCAO_A_PROGRAMACAO").mkdir(parents=True)
    (tmp_path / "aluno2" / "MATEMATICA_DISCRETA").mkdir(parents=True)
    (tmp_path / "shared" / "ALGEBRA_LINEAR").mkdir(parents=True)

    # Monkeypatch DATA_DIR
    monkeypatch.setattr(rag_service, "DATA_DIR", tmp_path)

    # Test list_subjects for student
    subjects_student = rag_service.list_subjects("aluno1")
    assert subjects_student == ["CALCULO_I", "INTRODUCAO_A_PROGRAMACAO"]

    # Admin no dashboard vê apenas suas matrículas (sem pasta própria = vazio)
    subjects_admin = rag_service.list_subjects("admin")
    assert subjects_admin == []

    # Painel admin lista todas as matérias do sistema
    all_subjects = rag_service.get_all_subjects_in_system()
    assert "ALGEBRA_LINEAR" in all_subjects
    assert "CALCULO_I" in all_subjects
    assert "INTRODUCAO_A_PROGRAMACAO" in all_subjects
    assert "MATEMATICA_DISCRETA" in all_subjects


def test_subject_files_endpoint_enforces_permissions(monkeypatch, tmp_path):
    (tmp_path / "aluno1" / "CALCULO_I").mkdir(parents=True)
    (tmp_path / "shared" / "ALGEBRA_LINEAR").mkdir(parents=True)
    
    # Mocking DATA_DIR and files service target
    monkeypatch.setattr(rag_service, "DATA_DIR", tmp_path)
    monkeypatch.setattr("app.services.materials_service.DATA_DIR", tmp_path)

    client = TestClient(app)

    # Student requests enrolled subject -> success (200)
    response = client.get("/subjects/CALCULO_I/files", headers={"X-User-Id": "aluno1"})
    assert response.status_code == 200

    # Student requests non-enrolled subject -> forbidden (403)
    response = client.get("/subjects/ALGEBRA_LINEAR/files", headers={"X-User-Id": "aluno1"})
    assert response.status_code == 403

    # Admin sem matrícula na matéria -> forbidden (403)
    response = client.get("/subjects/ALGEBRA_LINEAR/files", headers={"X-User-Id": "admin"})
    assert response.status_code == 403


def test_chat_message_endpoint_enforces_permissions(monkeypatch, tmp_path):
    # Setup directories
    (tmp_path / "aluno1" / "CALCULO_I").mkdir(parents=True)
    (tmp_path / "shared" / "ALGEBRA_LINEAR").mkdir(parents=True)

    # Mocking DATA_DIR
    monkeypatch.setattr(rag_service, "DATA_DIR", tmp_path)

    # Mock get_chat and set_chat to bypass disk read/write for chat metadata
    fake_chats = {
        "chat_calculo": {"subject": "CALCULO_I", "messages": []},
        "chat_algebra": {"subject": "ALGEBRA_LINEAR", "messages": []}
    }
    monkeypatch.setattr(
        "app.services.chat_pipeline.get_chat",
        lambda uid, cid: fake_chats.get(cid),
    )
    monkeypatch.setattr(
        "app.services.chat_pipeline.set_chat",
        lambda uid, cid, subj, msgs: None,
    )
    async def fake_classify(msg, subject=None):
        return "quick", ""

    async def fake_classify_dok(msg, subject=None, history=None):
        return DOKClassification(
            level=1,
            confidence=0.8,
            rationale="permission test classification",
            source="test",
            methodology_version="test",
            prompt_version="test",
            classifier_model="test",
        )

    monkeypatch.setattr(
        "app.services.question_analysis_service.classify_prompt",
        fake_classify,
    )
    monkeypatch.setattr(
        "app.services.question_analysis_service.classify_dok",
        fake_classify_dok,
    )
    
    async def fake_answer(*args, **kwargs):
        return "fake answer", "log", "model"
    monkeypatch.setattr("app.services.chat_pipeline.answer_with_groq", fake_answer)

    client = TestClient(app)

    # Student sends message to chat of enrolled subject -> success (200)
    response = client.post("/chat/chat_calculo/message", json={"message": "Olá"}, headers={"X-User-Id": "aluno1"})
    assert response.status_code == 200

    # Student sends message to chat of non-enrolled subject -> forbidden (403)
    response = client.post("/chat/chat_algebra/message", json={"message": "Olá"}, headers={"X-User-Id": "aluno1"})
    assert response.status_code == 403

    # Admin sem matrícula na matéria -> forbidden (403)
    response = client.post("/chat/chat_algebra/message", json={"message": "Olá"}, headers={"X-User-Id": "admin"})
    assert response.status_code == 403
