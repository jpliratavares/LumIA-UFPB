import sys
import types
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime

from fastapi.testclient import TestClient

from app import main as app_main
from app.schemas import SigaaLoginRequest
from app.services.dok_service import DOKClassification
from app.services import rag_service, token_service


TENANT_COUNT = 30


def test_30_simulated_tenants_login_chat_and_ask_questions_concurrently(
    monkeypatch,
    tmp_path,
):
    users = [f"tenant_user_{i:02d}" for i in range(TENANT_COUNT)]
    subjects_by_user = {user: f"SUBJECT_{i:02d}" for i, user in enumerate(users)}

    for user, subject in subjects_by_user.items():
        subject_dir = tmp_path / user / subject
        subject_dir.mkdir(parents=True)
        (subject_dir / "material.txt").write_text(
            f"Material isolated for {user} in {subject}",
            encoding="utf-8",
        )

    today = datetime.now().strftime("%Y-%m-%d")
    token_service._cache = {
        user: {"daily_limit": 100, "usage_today": 0, "last_reset_date": today}
        for user in users
    }
    monkeypatch.setattr(token_service, "_save_token_limits", lambda: None)
    monkeypatch.setattr(rag_service, "DATA_DIR", tmp_path)
    monkeypatch.setattr(rag_service, "_chats", {})

    def fake_sigaa_login(body: SigaaLoginRequest, mode: str = "login"):
        return {
            "user_name": f"Aluno {body.user_id}",
            "courses": [subjects_by_user[body.user_id]],
        }

    async def fake_classify_prompt(message: str, subject: str):
        return "rag", f"{subject}: {message}"

    async def fake_classify_dok(message: str, subject: str):
        return DOKClassification(
            level=1,
            confidence=0.8,
            rationale="tenant isolation test classification",
            source="test",
            methodology_version="test",
            prompt_version="test",
            classifier_model="test",
        )

    async def fake_answer_with_groq(
        message,
        hits,
        history,
        quick_mode=False,
        subject=None,
    ):
        return f"Resposta isolada para {subject}: {message}", "fake-log", "fake-model"

    monkeypatch.setattr(app_main, "run_sigaa_login", fake_sigaa_login)
    monkeypatch.setattr(app_main, "clean_sigaa_arg", lambda value: value)
    monkeypatch.setitem(
        sys.modules,
        "sigaa_sync_service",
        types.SimpleNamespace(
            sync_service=types.SimpleNamespace(start_sync=lambda *args, **kwargs: None)
        ),
    )
    monkeypatch.setattr(
        "app.services.question_analysis_service.classify_prompt",
        fake_classify_prompt,
    )
    monkeypatch.setattr(
        "app.services.question_analysis_service.classify_dok",
        fake_classify_dok,
    )
    monkeypatch.setattr(
        "app.services.chat_pipeline.answer_with_groq",
        fake_answer_with_groq,
    )
    monkeypatch.setattr(
        "app.services.chat_pipeline.ensure_store",
        lambda user_id, subject: (object(), {"docs": 1, "chunks": 1}),
    )
    monkeypatch.setattr(
        "app.services.chat_pipeline.search",
        lambda user_id, subject, query: [
            {
                "text": f"Hit isolated for {user_id}/{subject}",
                "source": f"{user_id}/{subject}/material.txt",
                "score": 0.99,
            }
        ],
    )
    monkeypatch.setattr(
        "app.services.chat_pipeline.save_question",
        lambda *args, **kwargs: None,
    )
    monkeypatch.setattr(
        "app.services.chat_pipeline._get_or_create_student",
        lambda user_id, subjects: {"profile_id": f"profile-{user_id}"},
    )
    monkeypatch.setattr(
        "app.services.chat_pipeline.record_learning_interaction",
        lambda *args, **kwargs: types.SimpleNamespace(
            interaction_id="interaction-test",
            interaction_status="success",
            profile_status="success",
        ),
    )
    monkeypatch.setattr(
        "app.services.chat_pipeline.save_pipeline_observation",
        lambda *args, **kwargs: None,
    )

    def run_user_flow(user: str):
        subject = subjects_by_user[user]
        client = TestClient(app_main.app)

        login_response = client.post(
            "/sigaa/login",
            json={
                "user_id": user,
                "username": f"{user}.sigaa",
                "password": "fake-password",
                "url": "https://sigaa.ufpb.br",
                "institution": "UFPB",
            },
        )
        assert login_response.status_code == 200, login_response.text
        login_payload = login_response.json()
        token = login_payload["token"]
        assert login_payload["subjects"] == [subject]

        headers = {"Authorization": f"Bearer {token}"}
        chat_response = client.post("/chat", json={"subject": subject}, headers=headers)
        assert chat_response.status_code == 200, chat_response.text
        chat_id = chat_response.json()["chat_id"]

        question = f"Explique o topico principal para {user}"
        message_response = client.post(
            f"/chat/{chat_id}/message",
            json={"message": question},
            headers=headers,
        )
        assert message_response.status_code == 200, message_response.text
        message_payload = message_response.json()
        assert message_payload["answer"] == f"Resposta isolada para {subject}: {question}"
        assert message_payload["hits"][0]["source"] == f"{user}/{subject}/material.txt"

        token_info_response = client.get("/api/user/token-info", headers=headers)
        assert token_info_response.status_code == 200, token_info_response.text
        token_info = token_info_response.json()
        assert token_info["user_id"] == user
        assert token_info["usage_today"] == 1
        assert token_info["remaining"] == 99

        return {
            "user": user,
            "subject": subject,
            "token": token,
            "chat_id": chat_id,
        }

    with ThreadPoolExecutor(max_workers=TENANT_COUNT) as executor:
        futures = [executor.submit(run_user_flow, user) for user in users]
        results = [future.result() for future in as_completed(futures)]

    assert len(results) == TENANT_COUNT
    assert {result["user"] for result in results} == set(users)

    for result in results:
        chats = rag_service.get_chats(result["user"])
        assert set(chats.keys()) == {result["chat_id"]}
        chat = chats[result["chat_id"]]
        assert chat["subject"] == result["subject"]
        assert len(chat["messages"]) == 2
        assert result["user"] in chat["messages"][0]["content"]

    first, second = results[0], results[1]
    cross_tenant_response = TestClient(app_main.app).post(
        f"/chat/{second['chat_id']}/message",
        json={"message": "tentativa de acesso cruzado"},
        headers={"Authorization": f"Bearer {first['token']}"},
    )
    assert cross_tenant_response.status_code == 404
    assert cross_tenant_response.json()["detail"] == "Chat nao encontrado"
