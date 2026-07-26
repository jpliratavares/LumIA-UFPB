# Review Package DOK Infra Task 3

## Base
45564c7

## Head
3be8d41a7eec3e334a85b57d97be3ff9503044cd

## Commits
3be8d41 fix: link pipeline metrics to interactions

## Stat
 apps/api/app/routes/chat.py             |  9 ++++++++-
 apps/api/test_chat_learning_pipeline.py | 16 +++++++++-------
 2 files changed, 17 insertions(+), 8 deletions(-)

## Diff
diff --git a/apps/api/app/routes/chat.py b/apps/api/app/routes/chat.py
index 5f97a15..aa01d34 100644
--- a/apps/api/app/routes/chat.py
+++ b/apps/api/app/routes/chat.py
@@ -98,33 +98,35 @@ def _get_or_create_student(user_id: str, subjects: list[str]) -> dict:
 def _save_metrics(
     trace_id: str,
     user_id: str,
     chat_id: str,
     subject: str,
     started_at: float,
     processing_times: dict[str, float],
     tokens: dict[str, int],
     status: str,
     model: str | None,
+    interaction_id: str | None,
 ) -> None:
     try:
         save_pipeline_metrics(
             trace_id=trace_id,
             student_id=user_id,
             chat_id=chat_id,
             subject=subject,
             pipeline_times={"total": time.perf_counter() - started_at},
             tokens=tokens,
             processing_times=processing_times,
             status=status,
             model=model,
             lumia_version=LUMIA_VERSION,
+            interaction_id=interaction_id,
         )
     except Exception as exc:
         logger.warning("Falha ao salvar metricas do pipeline: %s", exc)
 
 
 def _estimate_pipeline_tokens(
     question: str,
     history: list[dict[str, str]],
     hits: list[dict],
     answer: str,
@@ -310,20 +312,21 @@ async def send_message(
             _save_metrics(
                 trace_id,
                 user_id,
                 chat_id,
                 subject,
                 started_at,
                 processing_times,
                 _estimate_pipeline_tokens(body.message, chat["messages"], [], ""),
                 "error",
                 None,
+                None,
             )
             logger.exception("Chat: falha no RAG para %s: %s", subject, exc)
             raise HTTPException(
                 status_code=500,
                 detail="Falha ao recuperar materiais da disciplina",
             ) from exc
         processing_times["retrieval"] = time.perf_counter() - retrieval_started_at
         logger.info("Chat: busca retornou %d hits para %s (query: %s)", len(hits), subject, query_expandida[:50])
         answer_started_at = time.perf_counter()
         answer, log_msg, model_used = await answer_with_groq(
@@ -343,20 +346,21 @@ async def send_message(
         _save_metrics(
             trace_id,
             user_id,
             chat_id,
             subject,
             started_at,
             processing_times,
             tokens,
             "groq_error",
             model_used,
+            None,
         )
         logger.warning("Chat: erro Groq para %s; retornando sem fallback", subject)
         return MessageResponse(
             answer=answer,
             hits=[],
             log=log_msg,
             model=model_used,
             dok_level=dok.level,
             dok_confidence=dok.confidence,
             theme=theme,
@@ -367,37 +371,39 @@ async def send_message(
         try:
             save_question(user_id, subject, body.message, chat_id, answer)
         except Exception as exc:
             logger.warning("Falha ao salvar pergunta: %s", exc)
 
     assistant_msg = {"role": "assistant", "content": answer}
     chat["messages"].append(assistant_msg)
     set_chat(user_id, chat_id, subject, chat["messages"])
 
     persistence_status = "success"
+    interaction_id = None
     try:
         if student is None:
             student = _get_or_create_student(user_id, allowed_subjects)
-        save_student_interaction(
+        saved_interaction = save_student_interaction(
             student_id=user_id,
             profile_id=student["profile_id"],
             chat_id=chat_id,
             question=body.message,
             answer=answer,
             dok_level=dok.level,
             dok_confidence=dok.confidence,
             theme=theme,
             subject=subject,
             model=model_used,
             lumia_version=LUMIA_VERSION,
             trace_id=trace_id,
         )
+        interaction_id = saved_interaction["interaction_id"]
         interactions = list_student_interactions(user_id)
         cognitive_profile = analyze_cognitive_progression(interactions)
         save_student_learning_profile(
             student_id=user_id,
             profile_id=student["profile_id"],
             cognitive_profile=cognitive_profile,
             dok_distribution=build_dok_distribution(interactions),
             analysis_version=cognitive_profile["analysis_version"],
             model=model_used,
             lumia_version=LUMIA_VERSION,
@@ -409,20 +415,21 @@ async def send_message(
         _save_metrics(
             trace_id,
             user_id,
             chat_id,
             subject,
             started_at,
             processing_times,
             tokens,
             persistence_status,
             model_used,
+            interaction_id,
         )
 
     logger.info("Chat: resposta enviada para %s (modelo: %s)", subject, model_used)
     increment_user_usage(user_id)
 
     hit_models = [Hit(text=h["text"], source=h["source"], score=h.get("score")) for h in hits]
     return MessageResponse(
         answer=answer,
         hits=hit_models,
         log=log_msg,
diff --git a/apps/api/test_chat_learning_pipeline.py b/apps/api/test_chat_learning_pipeline.py
index 898a1c2..c47af02 100644
--- a/apps/api/test_chat_learning_pipeline.py
+++ b/apps/api/test_chat_learning_pipeline.py
@@ -65,31 +65,32 @@ def test_chat_message_persists_dok_interaction_profile_and_metrics(monkeypatch,
     assert data["trace_id"]
 
     interactions = learning_store.list_student_interactions("alice")
     assert len(interactions) == 1
     assert interactions[0]["question"] == "O que e derivada?"
 
     profile = learning_store.get_student_learning_profile("alice")
     assert profile is not None
     with sqlite3.connect(db_path) as connection:
         row = connection.execute(
-            "select trace_id, status, pipeline_times_json, tokens_json, processing_times_json "
+            "select trace_id, status, interaction_id, pipeline_times_json, tokens_json, processing_times_json "
             "from pipeline_metrics"
         ).fetchone()
     assert row[0] == data["trace_id"]
     assert row[1] == "success"
-    assert json.loads(row[2])["total"] >= 0
-    tokens = json.loads(row[3])
+    assert row[2] == interactions[0]["interaction_id"]
+    assert json.loads(row[3])["total"] >= 0
+    tokens = json.loads(row[4])
     assert tokens["question_tokens"] > 0
     assert tokens["answer_tokens"] > 0
     assert tokens["total_tokens"] > 0
-    processing_times = json.loads(row[4])
+    processing_times = json.loads(row[5])
     assert processing_times["dok_classification"] >= 0
     assert processing_times["prompt_classification"] >= 0
     assert processing_times["answer_generation"] >= 0
 
 
 def test_chat_message_records_groq_error_metrics_and_returns_metadata(monkeypatch, tmp_path):
     db_path = _prepare_chat(monkeypatch, tmp_path, create_student=False)
 
     async def fake_answer(question, hits, history, quick_mode=False, subject=None):
         return "Servico indisponivel", "upstream failure", "GROQ_ERROR"
@@ -161,15 +162,16 @@ def test_chat_message_records_metrics_when_rag_retrieval_fails(monkeypatch, tmp_
     client = TestClient(app)
     response = client.post(
         "/chat/chat-1/message",
         headers={"X-User-Id": "alice"},
         json={"message": "Explique integrais"},
     )
 
     assert response.status_code == 500
     with sqlite3.connect(db_path) as connection:
         row = connection.execute(
-            "select status, tokens_json, processing_times_json from pipeline_metrics"
+            "select status, interaction_id, tokens_json, processing_times_json from pipeline_metrics"
         ).fetchone()
     assert row[0] == "error"
-    assert json.loads(row[1])["total_tokens"] > 0
-    assert "retrieval" in json.loads(row[2])
+    assert row[1] is None
+    assert json.loads(row[2])["total_tokens"] > 0
+    assert "retrieval" in json.loads(row[3])
