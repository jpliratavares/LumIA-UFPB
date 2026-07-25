# Review Package Task 5 Re-review

## Base
b4d1503

## Head
7e2fd764689495318f825869536d6919d0d48cf2

## Commits
7e2fd76 fix: record chat pipeline token metrics
e8f993b feat: persist chat dok learning pipeline

## Stat
 apps/api/app/routes/chat.py             | 166 +++++++++++++++++++++++++++++++-
 apps/api/app/schemas.py                 |   4 +
 apps/api/test_chat_learning_pipeline.py | 146 ++++++++++++++++++++++++++++
 3 files changed, 315 insertions(+), 1 deletion(-)

## Diff
diff --git a/apps/api/app/routes/chat.py b/apps/api/app/routes/chat.py
index 816b999..1d2b621 100644
--- a/apps/api/app/routes/chat.py
+++ b/apps/api/app/routes/chat.py
@@ -1,28 +1,44 @@
 """Rotas de chat."""
 import asyncio
 import logging
+import time
 import uuid
 
 from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
 
 from app.schemas import (
     CreateChatRequest,
     MessageRequest,
     ChatResponse,
     ChatDetail,
     ChatSummary,
     MessageResponse,
     Hit,
 )
 from app.security import require_user_id, validate_path_component
-from app.services.llm_service import answer_with_groq, classify_prompt
+from app.config import LUMIA_VERSION
+from app.services.analytics_service import categorize_question
+from app.services.cognitive_progression_service import (
+    analyze_cognitive_progression,
+    build_dok_distribution,
+)
+from app.services.dok_service import classify_dok
+from app.services.learning_store import (
+    get_student,
+    list_student_interactions,
+    save_pipeline_metrics,
+    save_student_interaction,
+    save_student_learning_profile,
+    upsert_student,
+)
+from app.services.llm_service import _estimate_tokens, answer_with_groq, classify_prompt
 from app.services.questions_service import save_question
 from app.services.materials_service import list_subject_files as get_subject_files
 from app.services.rag_service import (
     ensure_store,
     search,
     get_chat,
     set_chat,
     list_chat_summaries,
     list_subjects,
     invalidate_user,
@@ -59,20 +75,61 @@ def _preindex_user(user_id: str) -> None:
     try:
         for subject in list_subjects(user_id):
             try:
                 ensure_store(user_id, subject)
             except Exception as exc:
                 logger.warning("Preindex falhou para %s: %s", subject, exc)
     except Exception as exc:
         logger.warning("Preindex falhou: %s", exc)
 
 
+def _get_or_create_student(user_id: str, subjects: list[str]) -> dict:
+    student = get_student(user_id)
+    if student is not None:
+        return student
+    return upsert_student(
+        student_id=user_id,
+        sigaa_user_id=user_id,
+        name=user_id,
+        role="student",
+        subjects=subjects,
+    )
+
+
+def _save_metrics(
+    trace_id: str,
+    user_id: str,
+    chat_id: str,
+    subject: str,
+    started_at: float,
+    processing_times: dict[str, float],
+    tokens: dict[str, int],
+    status: str,
+    model: str | None,
+) -> None:
+    try:
+        save_pipeline_metrics(
+            trace_id=trace_id,
+            student_id=user_id,
+            chat_id=chat_id,
+            subject=subject,
+            pipeline_times={"total": time.perf_counter() - started_at},
+            tokens=tokens,
+            processing_times=processing_times,
+            status=status,
+            model=model,
+            lumia_version=LUMIA_VERSION,
+        )
+    except Exception as exc:
+        logger.warning("Falha ao salvar metricas do pipeline: %s", exc)
+
+
 @router.post("/preindex")
 def preindex(
     background_tasks: BackgroundTasks,
     user_id: str = Depends(require_user_id),
 ):
     user_id = validate_path_component(user_id)
     background_tasks.add_task(_preindex_user, user_id)
     return {"status": "ok", "started": True}
 
 
@@ -154,20 +211,23 @@ def create_chat(body: CreateChatRequest, user_id: str = Depends(require_user_id)
     set_chat(user_id, chat_id, matching, [])
     return ChatResponse(chat_id=chat_id, subject=matching)
 
 
 @router.post("/chat/{chat_id}/message", response_model=MessageResponse)
 async def send_message(
     chat_id: str,
     body: MessageRequest,
     user_id: str = Depends(require_user_id),
 ):
+    started_at = time.perf_counter()
+    trace_id = str(uuid.uuid4())
+    processing_times: dict[str, float] = {}
     user_id = validate_path_component(user_id)
 
     can_use, msg = check_token_limit(user_id)
     if not can_use:
         raise HTTPException(status_code=429, detail=msg)
 
     chat = get_chat(user_id, chat_id)
     if not chat:
         raise HTTPException(status_code=404, detail="Chat nao encontrado")
 
@@ -183,60 +243,164 @@ async def send_message(
             detail="Acesso negado: você não tem acesso a esta matéria."
         )
 
     logger.info("Chat: processando mensagem para %s/%s", user_id, subject)
 
     user_msg = {"role": "user", "content": body.message}
     chat["messages"].append(user_msg)
     set_chat(user_id, chat_id, subject, chat["messages"])
 
     # Análise prévia: quick (saudação) vs rag (pergunta de conteúdo)
+    dok_started_at = time.perf_counter()
+    dok = await classify_dok(body.message, subject=subject)
+    processing_times["dok_classification"] = time.perf_counter() - dok_started_at
+    try:
+        theme = categorize_question(body.message)
+    except Exception as exc:
+        logger.warning("Falha ao categorizar pergunta: %s", exc)
+        theme = body.message[:80]
+
+    prompt_started_at = time.perf_counter()
     prompt_tipo, query_expandida = await classify_prompt(body.message, subject=subject)
+    processing_times["prompt_classification"] = time.perf_counter() - prompt_started_at
 
     if prompt_tipo == "quick":
         # Resposta rápida sem indexar/buscar
         hits = []
+        answer_started_at = time.perf_counter()
         answer, log_msg, model_used = await answer_with_groq(
             body.message, hits, chat["messages"], quick_mode=True, subject=subject
         )
+        processing_times["answer_generation"] = time.perf_counter() - answer_started_at
         logger.info("Chat: resposta quick para %s (modelo: %s)", subject, model_used)
     else:
         # RAG: indexar e buscar com query expandida
         loop = asyncio.get_event_loop()
+        retrieval_started_at = time.perf_counter()
         store, meta = await loop.run_in_executor(None, lambda: ensure_store(user_id, subject))
         logger.info("Chat: índice pronto para %s - %d chunks", subject, meta.get("chunks", 0))
 
         hits = await loop.run_in_executor(None, lambda: search(user_id, subject, query_expandida))
+        processing_times["retrieval"] = time.perf_counter() - retrieval_started_at
         logger.info("Chat: busca retornou %d hits para %s (query: %s)", len(hits), subject, query_expandida[:50])
+        answer_started_at = time.perf_counter()
         answer, log_msg, model_used = await answer_with_groq(
             body.message, hits, chat["messages"], subject=subject
         )
+        processing_times["answer_generation"] = time.perf_counter() - answer_started_at
+
+    try:
+        student = _get_or_create_student(user_id, allowed_subjects)
+    except Exception as exc:
+        logger.warning("Falha ao criar estudante para o chat: %s", exc)
+        student = None
+
+    question_tokens = _estimate_tokens(body.message)
+    history_tokens = sum(
+        _estimate_tokens(str(message.get("content", "")))
+        for message in chat["messages"]
+    )
+    context_tokens = sum(_estimate_tokens(str(hit.get("text", ""))) for hit in hits)
+    prompt_tokens = question_tokens + history_tokens + context_tokens
+    answer_tokens = _estimate_tokens(answer)
+    tokens = {
+        "question_tokens": question_tokens,
+        "history_tokens": history_tokens,
+        "context_tokens": context_tokens,
+        "prompt_tokens": prompt_tokens,
+        "answer_tokens": answer_tokens,
+        "total_tokens": prompt_tokens + answer_tokens,
+    }
 
     if model_used == "GROQ_ERROR":
+        _save_metrics(
+            trace_id,
+            user_id,
+            chat_id,
+            subject,
+            started_at,
+            processing_times,
+            tokens,
+            "groq_error",
+            model_used,
+        )
         logger.warning("Chat: erro Groq para %s; retornando sem fallback", subject)
         return MessageResponse(
             answer=answer,
             hits=[],
             log=log_msg,
             model=model_used,
+            dok_level=dok.level,
+            dok_confidence=dok.confidence,
+            theme=theme,
+            trace_id=trace_id,
         )
 
     if prompt_tipo != "quick":
         try:
             save_question(user_id, subject, body.message, chat_id, answer)
         except Exception as exc:
             logger.warning("Falha ao salvar pergunta: %s", exc)
 
     assistant_msg = {"role": "assistant", "content": answer}
     chat["messages"].append(assistant_msg)
     set_chat(user_id, chat_id, subject, chat["messages"])
 
+    persistence_status = "success"
+    try:
+        if student is None:
+            student = _get_or_create_student(user_id, allowed_subjects)
+        save_student_interaction(
+            student_id=user_id,
+            profile_id=student["profile_id"],
+            chat_id=chat_id,
+            question=body.message,
+            answer=answer,
+            dok_level=dok.level,
+            dok_confidence=dok.confidence,
+            theme=theme,
+            subject=subject,
+            model=model_used,
+            lumia_version=LUMIA_VERSION,
+            trace_id=trace_id,
+        )
+        interactions = list_student_interactions(user_id)
+        cognitive_profile = analyze_cognitive_progression(interactions)
+        save_student_learning_profile(
+            student_id=user_id,
+            profile_id=student["profile_id"],
+            cognitive_profile=cognitive_profile,
+            dok_distribution=build_dok_distribution(interactions),
+            analysis_version=cognitive_profile["analysis_version"],
+            model=model_used,
+            lumia_version=LUMIA_VERSION,
+        )
+    except Exception as exc:
+        persistence_status = "persistence_error"
+        logger.warning("Falha ao persistir aprendizagem do chat: %s", exc)
+    finally:
+        _save_metrics(
+            trace_id,
+            user_id,
+            chat_id,
+            subject,
+            started_at,
+            processing_times,
+            tokens,
+            persistence_status,
+            model_used,
+        )
+
     logger.info("Chat: resposta enviada para %s (modelo: %s)", subject, model_used)
     increment_user_usage(user_id)
 
     hit_models = [Hit(text=h["text"], source=h["source"], score=h.get("score")) for h in hits]
     return MessageResponse(
         answer=answer,
         hits=hit_models,
         log=log_msg,
         model=model_used,
+        dok_level=dok.level,
+        dok_confidence=dok.confidence,
+        theme=theme,
+        trace_id=trace_id,
     )
diff --git a/apps/api/app/schemas.py b/apps/api/app/schemas.py
index f56d976..3f13d78 100644
--- a/apps/api/app/schemas.py
+++ b/apps/api/app/schemas.py
@@ -39,20 +39,24 @@ class Hit(BaseModel):
     text: str
     source: str
     score: float | None = None
 
 
 class MessageResponse(BaseModel):
     answer: str
     hits: List[Hit]
     log: str | None = None
     model: str = "FAISS"
+    dok_level: int | None = None
+    dok_confidence: float | None = None
+    theme: str | None = None
+    trace_id: str | None = None
 
 
 class UploadRequest(BaseModel):
     subject: str
     filename: str
     content: str
 
 
 class SigaaLoginRequest(BaseModel):
     user_id: str
diff --git a/apps/api/test_chat_learning_pipeline.py b/apps/api/test_chat_learning_pipeline.py
new file mode 100644
index 0000000..37b2544
--- /dev/null
+++ b/apps/api/test_chat_learning_pipeline.py
@@ -0,0 +1,146 @@
+import json
+import sqlite3
+
+from fastapi.testclient import TestClient
+
+from app.main import app
+from app.services import learning_store, rag_service
+from app.services.dok_service import DOKClassification
+
+
+def _prepare_chat(monkeypatch, tmp_path, create_student=True):
+    db_path = tmp_path / "learning.sqlite3"
+    learning_store.init_learning_store(db_path)
+    if create_student:
+        learning_store.upsert_student(
+            student_id="alice",
+            sigaa_user_id="alice",
+            name="Alice",
+            role="student",
+            subjects=["CALCULO_I"],
+        )
+    monkeypatch.setattr(rag_service, "DATA_DIR", tmp_path)
+    monkeypatch.setattr(rag_service, "_chats", {})
+    rag_service.set_chat("alice", "chat-1", "CALCULO_I", [])
+
+    monkeypatch.setattr("app.routes.chat.check_token_limit", lambda user_id: (True, "ok"))
+    monkeypatch.setattr("app.routes.chat.increment_user_usage", lambda user_id: None)
+    monkeypatch.setattr("app.routes.chat.list_subjects", lambda user_id: ["CALCULO_I"])
+
+    async def fake_classify_prompt(message, subject=None):
+        return "quick", message
+
+    async def fake_classify_dok(message, subject=None):
+        return DOKClassification(
+            level=1,
+            confidence=0.8,
+            rationale="deterministic test classification",
+            source="test",
+        )
+
+    monkeypatch.setattr("app.routes.chat.classify_prompt", fake_classify_prompt)
+    monkeypatch.setattr("app.routes.chat.classify_dok", fake_classify_dok)
+    return db_path
+
+
+def test_chat_message_persists_dok_interaction_profile_and_metrics(monkeypatch, tmp_path):
+    db_path = _prepare_chat(monkeypatch, tmp_path)
+
+    async def fake_answer(question, hits, history, quick_mode=False, subject=None):
+        return "Resposta teste", None, "test-model"
+
+    monkeypatch.setattr("app.routes.chat.answer_with_groq", fake_answer)
+
+    client = TestClient(app)
+    response = client.post(
+        "/chat/chat-1/message",
+        headers={"X-User-Id": "alice"},
+        json={"message": "O que e derivada?"},
+    )
+
+    assert response.status_code == 200
+    data = response.json()
+    assert data["dok_level"] == 1
+    assert data["dok_confidence"] > 0
+    assert data["trace_id"]
+
+    interactions = learning_store.list_student_interactions("alice")
+    assert len(interactions) == 1
+    assert interactions[0]["question"] == "O que e derivada?"
+
+    profile = learning_store.get_student_learning_profile("alice")
+    assert profile is not None
+    with sqlite3.connect(db_path) as connection:
+        row = connection.execute(
+            "select trace_id, status, pipeline_times_json, tokens_json, processing_times_json "
+            "from pipeline_metrics"
+        ).fetchone()
+    assert row[0] == data["trace_id"]
+    assert row[1] == "success"
+    assert json.loads(row[2])["total"] >= 0
+    tokens = json.loads(row[3])
+    assert tokens["question_tokens"] > 0
+    assert tokens["answer_tokens"] > 0
+    assert tokens["total_tokens"] > 0
+    processing_times = json.loads(row[4])
+    assert processing_times["dok_classification"] >= 0
+    assert processing_times["prompt_classification"] >= 0
+    assert processing_times["answer_generation"] >= 0
+
+
+def test_chat_message_records_groq_error_metrics_and_returns_metadata(monkeypatch, tmp_path):
+    db_path = _prepare_chat(monkeypatch, tmp_path, create_student=False)
+
+    async def fake_answer(question, hits, history, quick_mode=False, subject=None):
+        return "Servico indisponivel", "upstream failure", "GROQ_ERROR"
+
+    monkeypatch.setattr("app.routes.chat.answer_with_groq", fake_answer)
+
+    client = TestClient(app)
+    response = client.post(
+        "/chat/chat-1/message",
+        headers={"X-User-Id": "alice"},
+        json={"message": "O que e derivada?"},
+    )
+
+    assert response.status_code == 200
+    data = response.json()
+    assert data["dok_level"] == 1
+    assert data["trace_id"]
+    student = learning_store.get_student("alice")
+    assert student is not None
+    assert student["profile_id"]
+    assert json.loads(student["subjects_json"]) == ["CALCULO_I"]
+    assert learning_store.list_student_interactions("alice") == []
+    with sqlite3.connect(db_path) as connection:
+        row = connection.execute(
+            "select trace_id, status, pipeline_times_json from pipeline_metrics"
+        ).fetchone()
+    assert row[0] == data["trace_id"]
+    assert row[1] == "groq_error"
+    assert json.loads(row[2])["total"] >= 0
+
+
+def test_chat_message_marks_metrics_when_learning_persistence_fails(monkeypatch, tmp_path):
+    db_path = _prepare_chat(monkeypatch, tmp_path)
+
+    async def fake_answer(question, hits, history, quick_mode=False, subject=None):
+        return "Resposta teste", None, "test-model"
+
+    def fail_interaction(**kwargs):
+        raise RuntimeError("database write failed")
+
+    monkeypatch.setattr("app.routes.chat.answer_with_groq", fake_answer)
+    monkeypatch.setattr("app.routes.chat.save_student_interaction", fail_interaction)
+
+    client = TestClient(app)
+    response = client.post(
+        "/chat/chat-1/message",
+        headers={"X-User-Id": "alice"},
+        json={"message": "O que e derivada?"},
+    )
+
+    assert response.status_code == 200
+    with sqlite3.connect(db_path) as connection:
+        status = connection.execute("select status from pipeline_metrics").fetchone()[0]
+    assert status == "persistence_error"
