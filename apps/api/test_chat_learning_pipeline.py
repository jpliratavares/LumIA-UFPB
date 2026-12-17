import json
import sqlite3

from fastapi.testclient import TestClient

from app.main import app
from app.services import learning_store, rag_service
from app.services.dok_service import DOKClassification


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

    monkeypatch.setattr("app.services.chat_pipeline.check_token_limit", lambda user_id: (True, "ok"))
    monkeypatch.setattr("app.services.chat_pipeline.increment_user_usage", lambda user_id: None)
    monkeypatch.setattr("app.services.chat_pipeline.list_subjects", lambda user_id: ["CALCULO_I"])

    async def fake_classify_prompt(message, subject=None):
        return "quick", message

    async def fake_classify_dok(message, subject=None, history=None):
        return DOKClassification(
            level=1,
            confidence=0.8,
            rationale="deterministic test classification",
            source="test",
            methodology_version="webb_dok_cognitive_load_v1",
            prompt_version="test_chat_pipeline_prompt_v1",
            classifier_model="deterministic-chat-test-classifier",
        )

    monkeypatch.setattr("app.services.question_analysis_service.classify_prompt", fake_classify_prompt)
    monkeypatch.setattr("app.services.question_analysis_service.classify_dok", fake_classify_dok)
    return db_path


def test_chat_pipeline_extraction_preserves_public_response_shape(monkeypatch, tmp_path):
    _prepare_chat(monkeypatch, tmp_path)

    async def fake_answer(question, hits, history, quick_mode=False, subject=None):
        return "Resposta teste", None, "test-model"

    monkeypatch.setattr("app.services.chat_pipeline.answer_with_groq", fake_answer)

    response = TestClient(app).post(
        "/chat/chat-1/message",
        headers={"X-User-Id": "alice"},
        json={"message": "O que e derivada?"},
    )

    assert response.status_code == 200
    assert set(response.json()).issuperset(
        {"answer", "hits", "log", "model", "dok_level", "dok_confidence", "theme", "trace_id"}
    )


def test_chat_message_persists_dok_interaction_profile_and_metrics(monkeypatch, tmp_path):
    db_path = _prepare_chat(monkeypatch, tmp_path)

    async def fake_answer(question, hits, history, quick_mode=False, subject=None):
        return "Resposta teste", None, "test-model"

    monkeypatch.setattr("app.services.chat_pipeline.answer_with_groq", fake_answer)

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
    assert interactions[0]["dok_source"] == "test"
    assert interactions[0]["dok_methodology_version"] == "webb_dok_cognitive_load_v1"
    assert interactions[0]["dok_prompt_version"] == "test_chat_pipeline_prompt_v1"
    assert interactions[0]["dok_classifier_model"] == "deterministic-chat-test-classifier"
    assert interactions[0]["dok_rationale"] == "deterministic test classification"

    profile = learning_store.get_student_learning_profile("alice")
    assert profile is not None
    with sqlite3.connect(db_path) as connection:
        row = connection.execute(
            "select trace_id, status, interaction_id, pipeline_times_json, tokens_json, "
            "processing_times_json, stage_statuses_json, classifier_metadata_json, "
            "analysis_metadata_json from pipeline_metrics"
        ).fetchone()
    assert row[0] == data["trace_id"]
    assert row[1] == "success"
    assert row[2] == interactions[0]["interaction_id"]
    assert json.loads(row[3])["total"] >= 0
    tokens = json.loads(row[4])
    assert tokens["question_tokens"] > 0
    assert tokens["answer_tokens"] > 0
    assert tokens["total_tokens"] > 0
    processing_times = json.loads(row[5])
    assert processing_times["dok_classification"] >= 0
    assert processing_times["prompt_classification"] >= 0
    assert processing_times["answer_generation"] >= 0
    assert json.loads(row[6])["dok_classification"] == "success"
    classifier_metadata = json.loads(row[7])
    assert classifier_metadata["dok_source"] == "test"
    assert classifier_metadata["interaction_type"] == "academic"
    analysis_metadata = json.loads(row[8])
    assert analysis_metadata["interaction_status"] == "success"
    assert analysis_metadata["profile_status"] == "rebuilt"


def test_operational_chat_interaction_does_not_rebuild_learning_profile(monkeypatch, tmp_path):
    db_path = _prepare_chat(monkeypatch, tmp_path)

    async def fake_answer(question, hits, history, quick_mode=False, subject=None):
        return "Ola", None, "test-model"

    monkeypatch.setattr("app.services.chat_pipeline.answer_with_groq", fake_answer)

    response = TestClient(app).post(
        "/chat/chat-1/message",
        headers={"X-User-Id": "alice"},
        json={"message": "Oi, tudo bem?"},
    )

    assert response.status_code == 200
    interactions = learning_store.list_student_interactions("alice")
    assert len(interactions) == 1
    assert interactions[0]["interaction_type"] == "operational"
    assert interactions[0]["learning_eligible"] == 0
    assert learning_store.get_student_learning_profile("alice") is None
    with sqlite3.connect(db_path) as connection:
        row = connection.execute(
            "select status, interaction_id from pipeline_metrics"
        ).fetchone()
    assert row[0] == "success"
    assert row[1] == interactions[0]["interaction_id"]


def test_operational_interaction_is_excluded_from_later_academic_profile_rebuild(
    monkeypatch, tmp_path
):
    _prepare_chat(monkeypatch, tmp_path)

    async def fake_answer(question, hits, history, quick_mode=False, subject=None):
        return "Resposta teste", None, "test-model"

    monkeypatch.setattr("app.services.chat_pipeline.answer_with_groq", fake_answer)

    client = TestClient(app)
    operational = client.post(
        "/chat/chat-1/message",
        headers={"X-User-Id": "alice"},
        json={"message": "Oi, tudo bem?"},
    )
    academic = client.post(
        "/chat/chat-1/message",
        headers={"X-User-Id": "alice"},
        json={"message": "O que e derivada?"},
    )

    assert operational.status_code == 200
    assert academic.status_code == 200
    interactions = learning_store.list_student_interactions("alice")
    assert [item["interaction_type"] for item in interactions] == [
        "operational",
        "academic",
    ]
    profile = learning_store.get_student_learning_profile("alice")
    assert json.loads(profile["dok_distribution_json"])["total"] == 1


def test_conceptual_how_question_persists_as_academic_dok_evidence(monkeypatch, tmp_path):
    _prepare_chat(monkeypatch, tmp_path)

    async def fake_answer(question, hits, history, quick_mode=False, subject=None):
        return "Resposta teste", None, "test-model"

    monkeypatch.setattr("app.services.chat_pipeline.answer_with_groq", fake_answer)

    response = TestClient(app).post(
        "/chat/chat-1/message",
        headers={"X-User-Id": "alice"},
        json={"message": "Como funciona a atribuicao de funcoes nao recursivas em Python?"},
    )

    assert response.status_code == 200
    interactions = learning_store.list_student_interactions("alice")
    assert len(interactions) == 1
    assert interactions[0]["dok_level"] == 1
    assert interactions[0]["interaction_type"] == "academic"
    assert interactions[0]["learning_eligible"] == 1
    profile = learning_store.get_student_learning_profile("alice")
    assert json.loads(profile["dok_distribution_json"])["total"] == 1


def test_operational_rag_message_does_not_feed_question_analytics(monkeypatch, tmp_path):
    _prepare_chat(monkeypatch, tmp_path)
    saved_questions = []

    async def fake_classify_prompt(message, subject=None):
        return "rag", message

    def fake_ensure_store(user_id, subject):
        return object(), {"chunks": 1}

    def fake_search(user_id, subject, query):
        return []

    async def fake_answer(question, hits, history, quick_mode=False, subject=None):
        return "Verifique seus materiais no menu.", None, "test-model"

    monkeypatch.setattr("app.services.question_analysis_service.classify_prompt", fake_classify_prompt)
    monkeypatch.setattr("app.services.chat_pipeline.ensure_store", fake_ensure_store)
    monkeypatch.setattr("app.services.chat_pipeline.search", fake_search)
    monkeypatch.setattr("app.services.chat_pipeline.answer_with_groq", fake_answer)
    monkeypatch.setattr(
        "app.services.chat_pipeline.save_question",
        lambda *args, **kwargs: saved_questions.append((args, kwargs)),
    )

    response = TestClient(app).post(
        "/chat/chat-1/message",
        headers={"X-User-Id": "alice"},
        json={"message": "Nao consigo acessar o material de CALCULO_I"},
    )

    assert response.status_code == 200
    assert saved_questions == []
    interactions = learning_store.list_student_interactions("alice")
    assert interactions[0]["interaction_type"] == "operational"
    assert interactions[0]["learning_eligible"] == 0


def test_live_chat_profile_uses_complete_interaction_history(monkeypatch, tmp_path):
    _prepare_chat(monkeypatch, tmp_path)
    student = learning_store.get_student("alice")
    for index in range(105):
        learning_store.save_student_interaction(
            student_id="alice",
            profile_id=student["profile_id"],
            chat_id="chat-1",
            question=f"Question {index}",
            answer="Answer",
            dok_level=1,
            dok_confidence=0.6,
            theme=None,
            subject="CALCULO_I",
            model="test-model",
            lumia_version="test-version",
            trace_id=f"trace-{index}",
            timestamp=float(index),
        )

    async def fake_answer(question, hits, history, quick_mode=False, subject=None):
        return "Resposta teste", None, "test-model"

    monkeypatch.setattr("app.services.chat_pipeline.answer_with_groq", fake_answer)

    response = TestClient(app).post(
        "/chat/chat-1/message",
        headers={"X-User-Id": "alice"},
        json={"message": "O que e derivada?"},
    )

    assert response.status_code == 200
    profile = learning_store.get_student_learning_profile("alice")
    assert json.loads(profile["dok_distribution_json"])["total"] == 106


def test_chat_message_records_groq_error_metrics_and_returns_metadata(monkeypatch, tmp_path):
    db_path = _prepare_chat(monkeypatch, tmp_path, create_student=False)

    async def fake_answer(question, hits, history, quick_mode=False, subject=None):
        return "Servico indisponivel", "upstream failure", "GROQ_ERROR"

    monkeypatch.setattr("app.services.chat_pipeline.answer_with_groq", fake_answer)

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
    student = learning_store.get_student("alice")
    assert student is not None
    assert student["profile_id"]
    assert json.loads(student["subjects_json"]) == ["CALCULO_I"]
    assert learning_store.list_student_interactions("alice") == []
    with sqlite3.connect(db_path) as connection:
        row = connection.execute(
            "select trace_id, status, interaction_id, pipeline_times_json from pipeline_metrics"
        ).fetchone()
    assert row[0] == data["trace_id"]
    assert row[1] == "groq_error"
    assert row[2] is None
    assert json.loads(row[3])["total"] >= 0


def test_chat_message_marks_metrics_when_learning_persistence_fails(monkeypatch, tmp_path):
    db_path = _prepare_chat(monkeypatch, tmp_path)

    async def fake_answer(question, hits, history, quick_mode=False, subject=None):
        return "Resposta teste", None, "test-model"

    def fail_record(**kwargs):
        raise RuntimeError("database write failed")

    monkeypatch.setattr("app.services.chat_pipeline.answer_with_groq", fake_answer)
    monkeypatch.setattr("app.services.chat_pipeline.record_learning_interaction", fail_record)

    client = TestClient(app)
    response = client.post(
        "/chat/chat-1/message",
        headers={"X-User-Id": "alice"},
        json={"message": "O que e derivada?"},
    )

    assert response.status_code == 200
    with sqlite3.connect(db_path) as connection:
        row = connection.execute(
            "select status, interaction_id from pipeline_metrics"
        ).fetchone()
    assert row[0] == "persistence_error"
    assert row[1] is None


def test_chat_message_marks_metrics_when_profile_rebuild_fails(monkeypatch, tmp_path):
    db_path = _prepare_chat(monkeypatch, tmp_path)

    async def fake_answer(question, hits, history, quick_mode=False, subject=None):
        return "Resposta teste", None, "test-model"

    def fail_rebuild(*args, **kwargs):
        raise RuntimeError("profile rebuild failed")

    monkeypatch.setattr("app.services.chat_pipeline.answer_with_groq", fake_answer)
    monkeypatch.setattr(
        learning_store,
        "rebuild_learning_profile_by_profile_id",
        fail_rebuild,
    )

    client = TestClient(app)
    response = client.post(
        "/chat/chat-1/message",
        headers={"X-User-Id": "alice"},
        json={"message": "O que e derivada?"},
    )

    assert response.status_code == 200
    data = response.json()
    assert data["answer"] == "Resposta teste"
    assert data["model"] == "test-model"

    interactions = learning_store.list_student_interactions("alice")
    assert len(interactions) == 1
    with sqlite3.connect(db_path) as connection:
        row = connection.execute(
            "select status, interaction_id, analysis_metadata_json from pipeline_metrics"
        ).fetchone()
    assert row[0] == "persistence_error"
    assert row[1] == interactions[0]["interaction_id"]
    analysis_metadata = json.loads(row[2])
    assert analysis_metadata["interaction_status"] == "success"
    assert analysis_metadata["profile_status"] == "error"


def test_chat_message_records_metrics_when_rag_retrieval_fails(monkeypatch, tmp_path):
    db_path = _prepare_chat(monkeypatch, tmp_path)

    async def fake_classify_prompt(message, subject=None):
        return "rag", message

    def fail_ensure_store(user_id, subject):
        raise RuntimeError("index unavailable")

    monkeypatch.setattr("app.services.question_analysis_service.classify_prompt", fake_classify_prompt)
    monkeypatch.setattr("app.services.chat_pipeline.ensure_store", fail_ensure_store)

    client = TestClient(app)
    response = client.post(
        "/chat/chat-1/message",
        headers={"X-User-Id": "alice"},
        json={"message": "Explique integrais"},
    )

    assert response.status_code == 500
    with sqlite3.connect(db_path) as connection:
        row = connection.execute(
            "select status, interaction_id, tokens_json, processing_times_json from pipeline_metrics"
        ).fetchone()
    assert row[0] == "error"
    assert row[1] is None
    assert json.loads(row[2])["total_tokens"] > 0
    assert "retrieval" in json.loads(row[3])

def test_curated_selection_does_not_become_student_dok_evidence(monkeypatch, tmp_path):
    import asyncio
    from app.services.chat_pipeline import ChatPipelineCommand, process_chat_message
    _prepare_chat(monkeypatch, tmp_path)
    async def answer(*args, **kwargs):
        return "Resposta teste", None, "test-model"
    monkeypatch.setattr("app.services.chat_pipeline.answer_with_groq", answer)
    result = asyncio.run(process_chat_message(ChatPipelineCommand("alice", "chat-1", "O que e derivada?", guided_question=True)))
    assert result["answer"] == "Resposta teste"
    assert learning_store.list_student_interactions("alice") == []
    assert learning_store.get_student_learning_profile("alice") is None
