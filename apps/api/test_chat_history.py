import json

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services import rag_service


@pytest.fixture
def client():
    return TestClient(app)


def test_list_and_get_chat_history(monkeypatch, tmp_path, client):
    user_dir = tmp_path / "aluno1" / "CALCULO_I"
    user_dir.mkdir(parents=True)
    chats_dir = tmp_path / "_chats" / "aluno1"
    chats_dir.mkdir(parents=True)

    chat_payload = {
        "subject": "CALCULO_I",
        "title": "Como derivar?",
        "updated_at": "2026-06-09T12:00:00+00:00",
        "messages": [
            {"role": "user", "content": "Como derivar?"},
            {"role": "assistant", "content": "Use as regras basicas."},
        ],
    }
    (chats_dir / "chat-1.json").write_text(
        json.dumps(chat_payload, ensure_ascii=False),
        encoding="utf-8",
    )

    monkeypatch.setattr(rag_service, "DATA_DIR", tmp_path)
    monkeypatch.setattr("app.services.subject_service.DATA_DIR", tmp_path)
    (tmp_path / "aluno1" / "_enrolled.json").write_text(
        json.dumps(
            {
                "subjects": [
                    {"id": "CALCULO_I", "name": "CALCULO I", "raw": "CALCULO I"},
                ]
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(
        rag_service,
        "list_subjects",
        lambda user_id: ["CALCULO_I"],
    )

    list_response = client.get(
        "/chat?subject=CALCULO_I",
        headers={"X-User-Id": "aluno1"},
    )
    assert list_response.status_code == 200
    payload = list_response.json()
    assert len(payload["chats"]) == 1
    assert payload["chats"][0]["chat_id"] == "chat-1"
    assert payload["chats"][0]["title"] == "Como derivar?"

    detail_response = client.get(
        "/chat/chat-1",
        headers={"X-User-Id": "aluno1"},
    )
    assert detail_response.status_code == 200
    detail = detail_response.json()
    assert detail["chat_id"] == "chat-1"
    assert len(detail["messages"]) == 2
    assert detail["messages"][0]["content"] == "Como derivar?"
