6765f01 feat: extract question analysis service
 apps/api/app/routes/chat.py                        | 33 +++------
 apps/api/app/services/question_analysis_service.py | 81 ++++++++++++++++++++++
 apps/api/test_chat_learning_pipeline.py            |  8 +--
 apps/api/test_question_analysis_service.py         | 33 +++++++++
 4 files changed, 127 insertions(+), 28 deletions(-)
diff --git a/apps/api/app/routes/chat.py b/apps/api/app/routes/chat.py
index f514bf2..b5a5f48 100644
--- a/apps/api/app/routes/chat.py
+++ b/apps/api/app/routes/chat.py
@@ -10,31 +10,29 @@ from app.schemas import (
     CreateChatRequest,
     MessageRequest,
     ChatResponse,
     ChatDetail,
     ChatSummary,
     MessageResponse,
     Hit,
 )
 from app.security import require_user_id, validate_path_component
 from app.config import LUMIA_VERSION
-from app.services.analytics_service import categorize_question
-from app.services.dok_service import classify_dok
-from app.services.interaction_semantics_service import classify_interaction_semantics
 from app.services.learning_store import (
     get_student,
     rebuild_learning_profile,
     save_pipeline_metrics,
     save_student_interaction,
     upsert_student,
 )
-from app.services.llm_service import _estimate_tokens, answer_with_groq, classify_prompt
+from app.services.llm_service import _estimate_tokens, answer_with_groq
+from app.services.question_analysis_service import analyze_question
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
@@ -265,40 +263,27 @@ async def send_message(
             detail="Acesso negado: você não tem acesso a esta matéria."
         )
 
     logger.info("Chat: processando mensagem para %s/%s", user_id, subject)
 
     user_msg = {"role": "user", "content": body.message}
     chat["messages"].append(user_msg)
     set_chat(user_id, chat_id, subject, chat["messages"])
 
     # Análise prévia: quick (saudação) vs rag (pergunta de conteúdo)
-    dok_started_at = time.perf_counter()
-    dok = await classify_dok(body.message, subject=subject)
-    processing_times["dok_classification"] = time.perf_counter() - dok_started_at
-    try:
-        theme = categorize_question(body.message)
-    except Exception as exc:
-        logger.warning("Falha ao categorizar pergunta: %s", exc)
-        theme = body.message[:80]
-
-    prompt_started_at = time.perf_counter()
-    prompt_tipo, query_expandida = await classify_prompt(body.message, subject=subject)
-    processing_times["prompt_classification"] = time.perf_counter() - prompt_started_at
-    semantics_started_at = time.perf_counter()
-    interaction_semantics = classify_interaction_semantics(
-        body.message,
-        subject=subject,
-        recent_messages=chat["messages"],
-        answer_strategy=prompt_tipo,
-    )
-    processing_times["interaction_semantics"] = time.perf_counter() - semantics_started_at
+    analysis = await analyze_question(body.message, subject, chat["messages"])
+    dok = analysis.dok
+    theme = analysis.theme
+    prompt_tipo = analysis.prompt_type
+    query_expandida = analysis.expanded_query
+    interaction_semantics = analysis.semantics
+    processing_times.update(analysis.processing_times)
 
     if prompt_tipo == "quick":
         # Resposta rápida sem indexar/buscar
         hits = []
         answer_started_at = time.perf_counter()
         answer, log_msg, model_used = await answer_with_groq(
             body.message, hits, chat["messages"], quick_mode=True, subject=subject
         )
         processing_times["answer_generation"] = time.perf_counter() - answer_started_at
         logger.info("Chat: resposta quick para %s (modelo: %s)", subject, model_used)
diff --git a/apps/api/app/services/question_analysis_service.py b/apps/api/app/services/question_analysis_service.py
new file mode 100644
index 0000000..c578ab2
--- /dev/null
+++ b/apps/api/app/services/question_analysis_service.py
@@ -0,0 +1,81 @@
+"""Question analysis orchestration for chat messages."""
+import logging
+import time
+from dataclasses import dataclass
+
+from app.services.analytics_service import categorize_question
+from app.services.dok_service import DOKClassification, classify_dok
+from app.services.interaction_semantics_service import (
+    InteractionSemantics,
+    classify_interaction_semantics,
+)
+from app.services.llm_service import classify_prompt
+
+logger = logging.getLogger(__name__)
+
+
+@dataclass(frozen=True)
+class QuestionAnalysis:
+    dok: DOKClassification
+    theme: str | None
+    prompt_type: str
+    expanded_query: str
+    semantics: InteractionSemantics
+    processing_times: dict[str, float]
+    classifier_metadata: dict
+    stage_statuses: dict
+
+
+async def analyze_question(
+    message: str,
+    subject: str | None,
+    history: list[dict],
+) -> QuestionAnalysis:
+    processing_times: dict[str, float] = {}
+    stage_statuses: dict = {}
+
+    dok_started_at = time.perf_counter()
+    dok = await classify_dok(message, subject=subject)
+    processing_times["dok_classification"] = time.perf_counter() - dok_started_at
+    stage_statuses["dok_classification"] = "success"
+
+    try:
+        theme = categorize_question(message)
+        stage_statuses["question_theme"] = "success"
+    except Exception as exc:
+        logger.warning("Falha ao categorizar pergunta: %s", exc)
+        theme = message[:80]
+        stage_statuses["question_theme"] = "fallback"
+
+    prompt_started_at = time.perf_counter()
+    prompt_type, expanded_query = await classify_prompt(message, subject=subject)
+    processing_times["prompt_classification"] = time.perf_counter() - prompt_started_at
+    stage_statuses["prompt_classification"] = "success"
+
+    semantics_started_at = time.perf_counter()
+    semantics = classify_interaction_semantics(
+        message,
+        subject=subject,
+        recent_messages=history,
+        answer_strategy=prompt_type,
+    )
+    processing_times["interaction_semantics"] = time.perf_counter() - semantics_started_at
+    stage_statuses["interaction_semantics"] = "success"
+
+    return QuestionAnalysis(
+        dok=dok,
+        theme=theme,
+        prompt_type=prompt_type,
+        expanded_query=expanded_query,
+        semantics=semantics,
+        processing_times=processing_times,
+        classifier_metadata={
+            "dok_source": dok.source,
+            "dok_methodology_version": dok.methodology_version,
+            "dok_prompt_version": dok.prompt_version,
+            "dok_classifier_model": dok.classifier_model,
+            "prompt_type": prompt_type,
+            "interaction_type": semantics.kind,
+        },
+        stage_statuses=stage_statuses,
+    )
diff --git a/apps/api/test_chat_learning_pipeline.py b/apps/api/test_chat_learning_pipeline.py
index c797b59..4afa4ef 100644
--- a/apps/api/test_chat_learning_pipeline.py
+++ b/apps/api/test_chat_learning_pipeline.py
@@ -34,22 +34,22 @@ def _prepare_chat(monkeypatch, tmp_path, create_student=True):
         return DOKClassification(
             level=1,
             confidence=0.8,
             rationale="deterministic test classification",
             source="test",
             methodology_version="webb_dok_cognitive_load_v1",
             prompt_version="test_chat_pipeline_prompt_v1",
             classifier_model="deterministic-chat-test-classifier",
         )
 
-    monkeypatch.setattr("app.routes.chat.classify_prompt", fake_classify_prompt)
-    monkeypatch.setattr("app.routes.chat.classify_dok", fake_classify_dok)
+    monkeypatch.setattr("app.services.question_analysis_service.classify_prompt", fake_classify_prompt)
+    monkeypatch.setattr("app.services.question_analysis_service.classify_dok", fake_classify_dok)
     return db_path
 
 
 def test_chat_message_persists_dok_interaction_profile_and_metrics(monkeypatch, tmp_path):
     db_path = _prepare_chat(monkeypatch, tmp_path)
 
     async def fake_answer(question, hits, history, quick_mode=False, subject=None):
         return "Resposta teste", None, "test-model"
 
     monkeypatch.setattr("app.routes.chat.answer_with_groq", fake_answer)
@@ -167,21 +167,21 @@ def test_operational_rag_message_does_not_feed_question_analytics(monkeypatch, t
 
     def fake_ensure_store(user_id, subject):
         return object(), {"chunks": 1}
 
     def fake_search(user_id, subject, query):
         return []
 
     async def fake_answer(question, hits, history, quick_mode=False, subject=None):
         return "Verifique seus materiais no menu.", None, "test-model"
 
-    monkeypatch.setattr("app.routes.chat.classify_prompt", fake_classify_prompt)
+    monkeypatch.setattr("app.services.question_analysis_service.classify_prompt", fake_classify_prompt)
     monkeypatch.setattr("app.routes.chat.ensure_store", fake_ensure_store)
     monkeypatch.setattr("app.routes.chat.search", fake_search)
     monkeypatch.setattr("app.routes.chat.answer_with_groq", fake_answer)
     monkeypatch.setattr(
         "app.routes.chat.save_question",
         lambda *args, **kwargs: saved_questions.append((args, kwargs)),
     )
 
     response = TestClient(app).post(
         "/chat/chat-1/message",
@@ -296,21 +296,21 @@ def test_chat_message_marks_metrics_when_learning_persistence_fails(monkeypatch,
 
 def test_chat_message_records_metrics_when_rag_retrieval_fails(monkeypatch, tmp_path):
     db_path = _prepare_chat(monkeypatch, tmp_path)
 
     async def fake_classify_prompt(message, subject=None):
         return "rag", message
 
     def fail_ensure_store(user_id, subject):
         raise RuntimeError("index unavailable")
 
-    monkeypatch.setattr("app.routes.chat.classify_prompt", fake_classify_prompt)
+    monkeypatch.setattr("app.services.question_analysis_service.classify_prompt", fake_classify_prompt)
     monkeypatch.setattr("app.routes.chat.ensure_store", fail_ensure_store)
 
     client = TestClient(app)
     response = client.post(
         "/chat/chat-1/message",
         headers={"X-User-Id": "alice"},
         json={"message": "Explique integrais"},
     )
 
     assert response.status_code == 500
diff --git a/apps/api/test_question_analysis_service.py b/apps/api/test_question_analysis_service.py
new file mode 100644
index 0000000..60192a4
--- /dev/null
+++ b/apps/api/test_question_analysis_service.py
@@ -0,0 +1,33 @@
+import asyncio
+
+from app.services.dok_service import DOKClassification
+from app.services.question_analysis_service import analyze_question
+
+
+def test_question_analysis_returns_dok_semantics_and_stage_metadata(monkeypatch):
+    async def fake_dok(message, subject=None):
+        return DOKClassification(
+            level=1,
+            confidence=0.6,
+            rationale="recall",
+            source="heuristic",
+            methodology_version="webb_dok_cognitive_load_v1",
+            prompt_version=None,
+            classifier_model=None,
+        )
+
+    async def fake_prompt(message, subject=None):
+        return "quick", message
+
+    monkeypatch.setattr("app.services.question_analysis_service.classify_dok", fake_dok)
+    monkeypatch.setattr("app.services.question_analysis_service.classify_prompt", fake_prompt)
+    monkeypatch.setattr("app.services.question_analysis_service.categorize_question", lambda message: "Definicao")
+
+    result = asyncio.run(analyze_question("O que e derivada?", "CALCULO_I", []))
+
+    assert result.dok.level == 1
+    assert result.semantics.kind == "academic"
+    assert result.prompt_type == "quick"
+    assert result.classifier_metadata["dok_source"] == "heuristic"
+    assert "dok_classification" in result.processing_times
+    assert result.stage_statuses["dok_classification"] == "success"
