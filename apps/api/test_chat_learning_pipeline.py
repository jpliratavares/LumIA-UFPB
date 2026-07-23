import json
import sqlite3

from fastapi.testclient import TestClient

from app.main import app
from app.services import learning_store, rag_service


def _prepare_chat(monkeypatch, tmp_path, create_student=True):
    db_path = tmp_path / "learning.sqlite3"
    learning_store.init_learning_store(db_path)
    if create_student:
        learning_store.upsert_student(
            student_id="alice",
            sigaa_user_id="alice",
            name="Alice",
            role="student",
            subjects=["CALCULO_I"],
        )
    monkeypatch.setattr(rag_service, "DATA_DIR", tmp_path)
    monkeypatch.setattr(rag_service, "_chats", {})
    rag_service.set_chat("alice", "chat-1", "CALCULO_I", [])

    monkeypatch.setattr("app.routes.chat.check_token_limit", lambda user_id: (True, "ok"))
    monkeypatch.setattr("app.routes.chat.increment_user_usage", lambda user_id: None)
    monkeypatch.setattr("app.routes.chat.list_subjects", lambda user_id: ["CALCULO_I"])

    async def fake_classify_prompt(message, subject=None):
        return "quick", message

    monkeypatch.setattr("app.routes.chat.classify_prompt", fake_classify_prompt)
    return db_path


def test_chat_message_persists_dok_interaction_profile_and_metrics(monkeypatch, tmp_path):
    _prepare_chat(monkeypatch, tmp_path)

    async def fake_answer(question, hits, history, quick_mode=False, subject=None):
        return "Resposta teste", None, "test-model"

    monkeypatch.setattr("app.routes.chat.answer_with_groq", fake_answer)

    client = TestClient(app)
    response = client.post(
        "/chat/chat-1/message",
        headers={"X-User-Id": "alice"},
        json={"message": "O que e derivada?"},
    )

    assert response.status_code == 200
    data = response.json()
    assert data["dok_level"] == 1
    assert data["dok_confidence"] > 0
    assert data["trace_id"]

    interactions = learning_store.list_student_interactions("alice")
    assert len(interactions) == 1
    assert interactions[0]["question"] == "O que e derivada?"

    profile = learning_store.get_student_learning_profile("alice")
    assert profile is not None


def test_chat_message_records_groq_error_metrics_and_returns_metadata(monkeypatch, tmp_path):
    db_path = _prepare_chat(monkeypatch, tmp_path, create_student=False)

    async def fake_answer(question, hits, history, quick_mode=False, subject=None):
        return "Servico indisponivel", "upstream failure", "GROQ_ERROR"

    monkeypatch.setattr("app.routes.chat.answer_with_groq", fake_answer)

    client = TestClient(app)
    response = client.post(
        "/chat/chat-1/message",
        headers={"X-User-Id": "alice"},
        json={"message": "O que e derivada?"},
    )

    assert response.status_code == 200
    data = response.json()
    assert data["dok_level"] == 1
    assert data["trace_id"]
    assert learning_store.get_student("alice") is not None
    assert learning_store.list_student_interactions("alice") == []
    with sqlite3.connect(db_path) as connection:
        row = connection.execute(
            "select trace_id, status, pipeline_times_json from pipeline_metrics"
        ).fetchone()
    assert row[0] == data["trace_id"]
    assert row[1] == "groq_error"
    assert json.loads(row[2])["total"] >= 0
