7aecfdc fix: mark profile rebuild failures in metrics
42fa087 feat: record learning and observability outcomes
 apps/api/app/routes/chat.py                        | 65 ++++++++++++----
 .../api/app/services/learning_recording_service.py | 89 ++++++++++++++++++++++
 apps/api/app/services/pipeline_observer.py         | 39 ++++++++++
 apps/api/test_chat_learning_pipeline.py            | 57 +++++++++++++-
 apps/api/test_learning_recording_service.py        | 77 +++++++++++++++++++
 apps/api/test_pipeline_observer.py                 | 31 ++++++++
 6 files changed, 338 insertions(+), 20 deletions(-)
diff --git a/apps/api/app/routes/chat.py b/apps/api/app/routes/chat.py
index b5a5f48..2344cf8 100644
--- a/apps/api/app/routes/chat.py
+++ b/apps/api/app/routes/chat.py
@@ -12,26 +12,25 @@ from app.schemas import (
     ChatResponse,
     ChatDetail,
     ChatSummary,
     MessageResponse,
     Hit,
 )
 from app.security import require_user_id, validate_path_component
 from app.config import LUMIA_VERSION
 from app.services.learning_store import (
     get_student,
-    rebuild_learning_profile,
-    save_pipeline_metrics,
-    save_student_interaction,
     upsert_student,
 )
+from app.services.learning_recording_service import record_learning_interaction
 from app.services.llm_service import _estimate_tokens, answer_with_groq
+from app.services.pipeline_observer import save_pipeline_observation
 from app.services.question_analysis_service import analyze_question
 from app.services.questions_service import save_question
 from app.services.materials_service import list_subject_files as get_subject_files
 from app.services.rag_service import (
     ensure_store,
     search,
     get_chat,
     set_chat,
     list_chat_summaries,
     list_subjects,
@@ -85,39 +84,47 @@ def _get_or_create_student(user_id: str, subjects: list[str]) -> dict:
         sigaa_user_id=user_id,
         name=user_id,
         role="student",
         subjects=subjects,
     )
 
 
 def _save_metrics(
     trace_id: str,
     user_id: str,
+    profile_id: str | None,
     chat_id: str,
     subject: str,
     started_at: float,
     processing_times: dict[str, float],
     tokens: dict[str, int],
     status: str,
     model: str | None,
     interaction_id: str | None,
+    stage_statuses: dict,
+    classifier_metadata: dict,
+    analysis_metadata: dict,
 ) -> None:
     try:
-        save_pipeline_metrics(
+        save_pipeline_observation(
             trace_id=trace_id,
-            student_id=user_id,
+            user_id=user_id,
+            profile_id=profile_id,
             chat_id=chat_id,
             subject=subject,
             pipeline_times={"total": time.perf_counter() - started_at},
             tokens=tokens,
             processing_times=processing_times,
-            status=status,
+            request_status=status,
+            stage_statuses=stage_statuses,
+            classifier_metadata=classifier_metadata,
+            analysis_metadata=analysis_metadata,
             model=model,
             lumia_version=LUMIA_VERSION,
             interaction_id=interaction_id,
         )
     except Exception as exc:
         logger.warning("Falha ao salvar metricas do pipeline: %s", exc)
 
 
 def _estimate_pipeline_tokens(
     question: str,
@@ -234,20 +241,23 @@ def create_chat(body: CreateChatRequest, user_id: str = Depends(require_user_id)
 
 @router.post("/chat/{chat_id}/message", response_model=MessageResponse)
 async def send_message(
     chat_id: str,
     body: MessageRequest,
     user_id: str = Depends(require_user_id),
 ):
     started_at = time.perf_counter()
     trace_id = str(uuid.uuid4())
     processing_times: dict[str, float] = {}
+    stage_statuses: dict = {}
+    classifier_metadata: dict = {}
+    student: dict | None = None
     user_id = validate_path_component(user_id)
 
     can_use, msg = check_token_limit(user_id)
     if not can_use:
         raise HTTPException(status_code=429, detail=msg)
 
     chat = get_chat(user_id, chat_id)
     if not chat:
         raise HTTPException(status_code=404, detail="Chat nao encontrado")
 
@@ -270,20 +280,22 @@ async def send_message(
     set_chat(user_id, chat_id, subject, chat["messages"])
 
     # Análise prévia: quick (saudação) vs rag (pergunta de conteúdo)
     analysis = await analyze_question(body.message, subject, chat["messages"])
     dok = analysis.dok
     theme = analysis.theme
     prompt_tipo = analysis.prompt_type
     query_expandida = analysis.expanded_query
     interaction_semantics = analysis.semantics
     processing_times.update(analysis.processing_times)
+    stage_statuses = dict(analysis.stage_statuses)
+    classifier_metadata = dict(analysis.classifier_metadata)
 
     if prompt_tipo == "quick":
         # Resposta rápida sem indexar/buscar
         hits = []
         answer_started_at = time.perf_counter()
         answer, log_msg, model_used = await answer_with_groq(
             body.message, hits, chat["messages"], quick_mode=True, subject=subject
         )
         processing_times["answer_generation"] = time.perf_counter() - answer_started_at
         logger.info("Chat: resposta quick para %s (modelo: %s)", subject, model_used)
@@ -294,28 +306,35 @@ async def send_message(
         try:
             store, meta = await loop.run_in_executor(None, lambda: ensure_store(user_id, subject))
             logger.info("Chat: indice pronto para %s - %d chunks", subject, meta.get("chunks", 0))
 
             hits = await loop.run_in_executor(None, lambda: search(user_id, subject, query_expandida))
         except Exception as exc:
             processing_times["retrieval"] = time.perf_counter() - retrieval_started_at
             _save_metrics(
                 trace_id,
                 user_id,
+                student["profile_id"] if student is not None else None,
                 chat_id,
                 subject,
                 started_at,
                 processing_times,
                 _estimate_pipeline_tokens(body.message, chat["messages"], [], ""),
                 "error",
                 None,
                 None,
+                stage_statuses,
+                classifier_metadata,
+                {
+                    "interaction_status": "skipped",
+                    "profile_status": "skipped",
+                },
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
@@ -328,28 +347,35 @@ async def send_message(
     except Exception as exc:
         logger.warning("Falha ao criar estudante para o chat: %s", exc)
         student = None
 
     tokens = _estimate_pipeline_tokens(body.message, chat["messages"], hits, answer)
 
     if model_used == "GROQ_ERROR":
         _save_metrics(
             trace_id,
             user_id,
+            student["profile_id"] if student is not None else None,
             chat_id,
             subject,
             started_at,
             processing_times,
             tokens,
             "groq_error",
             model_used,
             None,
+            stage_statuses,
+            classifier_metadata,
+            {
+                "interaction_status": "skipped",
+                "profile_status": "skipped",
+            },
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
@@ -361,68 +387,75 @@ async def send_message(
             save_question(user_id, subject, body.message, chat_id, answer)
         except Exception as exc:
             logger.warning("Falha ao salvar pergunta: %s", exc)
 
     assistant_msg = {"role": "assistant", "content": answer}
     chat["messages"].append(assistant_msg)
     set_chat(user_id, chat_id, subject, chat["messages"])
 
     persistence_status = "success"
     interaction_id = None
+    profile_status = "skipped"
+    interaction_status = "skipped"
     try:
         if student is None:
             student = _get_or_create_student(user_id, allowed_subjects)
-        saved_interaction = save_student_interaction(
-            student_id=user_id,
+        record_result = record_learning_interaction(
             profile_id=student["profile_id"],
+            user_id=user_id,
             chat_id=chat_id,
             question=body.message,
             answer=answer,
             dok_level=dok.level,
             dok_confidence=dok.confidence,
             dok_source=dok.source,
             dok_methodology_version=dok.methodology_version,
             dok_prompt_version=dok.prompt_version,
             dok_classifier_model=dok.classifier_model,
             dok_rationale=dok.rationale,
             theme=theme,
             subject=subject,
-            model=model_used,
+            answer_model=model_used,
             lumia_version=LUMIA_VERSION,
             trace_id=trace_id,
             interaction_type=interaction_semantics.kind,
             interaction_type_confidence=interaction_semantics.confidence,
             interaction_type_reason=interaction_semantics.reason,
             learning_eligible=interaction_semantics.learning_eligible,
         )
-        interaction_id = saved_interaction["interaction_id"]
-        if interaction_semantics.learning_eligible:
-            rebuild_learning_profile(
-                user_id,
-                model=model_used,
-                lumia_version=LUMIA_VERSION,
-            )
+        interaction_id = record_result.interaction_id
+        interaction_status = record_result.interaction_status
+        profile_status = record_result.profile_status
+        if interaction_status != "success" or profile_status == "error":
+            persistence_status = "persistence_error"
     except Exception as exc:
         persistence_status = "persistence_error"
         logger.warning("Falha ao persistir aprendizagem do chat: %s", exc)
     finally:
         _save_metrics(
             trace_id,
             user_id,
+            student["profile_id"] if student is not None else None,
             chat_id,
             subject,
             started_at,
             processing_times,
             tokens,
             persistence_status,
             model_used,
             interaction_id,
+            stage_statuses,
+            classifier_metadata,
+            {
+                "interaction_status": interaction_status,
+                "profile_status": profile_status,
+            },
         )
 
     logger.info("Chat: resposta enviada para %s (modelo: %s)", subject, model_used)
     increment_user_usage(user_id)
 
     hit_models = [Hit(text=h["text"], source=h["source"], score=h.get("score")) for h in hits]
     return MessageResponse(
         answer=answer,
         hits=hit_models,
         log=log_msg,
diff --git a/apps/api/app/services/learning_recording_service.py b/apps/api/app/services/learning_recording_service.py
new file mode 100644
index 0000000..b6e690f
--- /dev/null
+++ b/apps/api/app/services/learning_recording_service.py
@@ -0,0 +1,89 @@
+"""Learning interaction recording and profile rebuild orchestration."""
+from dataclasses import dataclass
+
+from app.services import learning_store
+
+
+@dataclass(frozen=True)
+class LearningRecordResult:
+    interaction_id: str | None
+    interaction_status: str
+    profile_status: str
+
+
+def record_learning_interaction(
+    *,
+    profile_id: str,
+    user_id: str,
+    chat_id: str,
+    question: str,
+    answer: str,
+    dok_level: int,
+    dok_confidence: float,
+    dok_source: str | None,
+    dok_methodology_version: str | None,
+    dok_prompt_version: str | None,
+    dok_classifier_model: str | None,
+    dok_rationale: str | None,
+    interaction_type: str,
+    interaction_type_confidence: float,
+    interaction_type_reason: str | None,
+    learning_eligible: bool,
+    theme: str | None,
+    subject: str | None,
+    answer_model: str | None,
+    lumia_version: str | None,
+    trace_id: str | None,
+) -> LearningRecordResult:
+    student = learning_store.get_student_by_profile_id(profile_id)
+    if student is None:
+        return LearningRecordResult(
+            interaction_id=None,
+            interaction_status="error",
+            profile_status="error",
+        )
+
+    interaction = learning_store.save_student_interaction(
+        student_id=student["student_id"],
+        profile_id=profile_id,
+        chat_id=chat_id,
+        question=question,
+        answer=answer,
+        dok_level=dok_level,
+        dok_confidence=dok_confidence,
+        dok_source=dok_source,
+        dok_methodology_version=dok_methodology_version,
+        dok_prompt_version=dok_prompt_version,
+        dok_classifier_model=dok_classifier_model,
+        dok_rationale=dok_rationale,
+        interaction_type=interaction_type,
+        interaction_type_confidence=interaction_type_confidence,
+        interaction_type_reason=interaction_type_reason,
+        learning_eligible=learning_eligible,
+        theme=theme,
+        subject=subject,
+        model=answer_model,
+        lumia_version=lumia_version,
+        trace_id=trace_id,
+    )
+
+    if not learning_eligible:
+        return LearningRecordResult(
+            interaction_id=interaction["interaction_id"],
+            interaction_status="success",
+            profile_status="skipped",
+        )
+
+    try:
+        profile = learning_store.rebuild_learning_profile_by_profile_id(
+            profile_id,
+            model=answer_model,
+            lumia_version=lumia_version,
+        )
+    except Exception:
+        profile = None
+    return LearningRecordResult(
+        interaction_id=interaction["interaction_id"],
+        interaction_status="success",
+        profile_status="rebuilt" if profile is not None else "error",
+    )
diff --git a/apps/api/app/services/pipeline_observer.py b/apps/api/app/services/pipeline_observer.py
new file mode 100644
index 0000000..567522e
--- /dev/null
+++ b/apps/api/app/services/pipeline_observer.py
@@ -0,0 +1,39 @@
+"""Pipeline observability persistence."""
+from app.services import learning_store
+
+
+def save_pipeline_observation(
+    *,
+    trace_id: str,
+    profile_id: str | None,
+    interaction_id: str | None,
+    user_id: str,
+    chat_id: str | None,
+    subject: str | None,
+    pipeline_times: dict,
+    tokens: dict,
+    processing_times: dict,
+    request_status: str,
+    stage_statuses: dict,
+    classifier_metadata: dict,
+    analysis_metadata: dict,
+    model: str | None,
+    lumia_version: str | None,
+) -> dict:
+    return learning_store.save_pipeline_metrics(
+        trace_id=trace_id,
+        student_id=user_id,
+        profile_id=profile_id,
+        chat_id=chat_id,
+        subject=subject,
+        pipeline_times=pipeline_times,
+        tokens=tokens,
+        processing_times=processing_times,
+        stage_statuses=stage_statuses,
+        classifier_metadata=classifier_metadata,
+        analysis_metadata=analysis_metadata,
+        status=request_status,
+        model=model,
+        lumia_version=lumia_version,
+        interaction_id=interaction_id,
+    )
diff --git a/apps/api/test_chat_learning_pipeline.py b/apps/api/test_chat_learning_pipeline.py
index 4afa4ef..e7df1df 100644
--- a/apps/api/test_chat_learning_pipeline.py
+++ b/apps/api/test_chat_learning_pipeline.py
@@ -73,35 +73,43 @@ def test_chat_message_persists_dok_interaction_profile_and_metrics(monkeypatch,
     assert interactions[0]["dok_source"] == "test"
     assert interactions[0]["dok_methodology_version"] == "webb_dok_cognitive_load_v1"
     assert interactions[0]["dok_prompt_version"] == "test_chat_pipeline_prompt_v1"
     assert interactions[0]["dok_classifier_model"] == "deterministic-chat-test-classifier"
     assert interactions[0]["dok_rationale"] == "deterministic test classification"
 
     profile = learning_store.get_student_learning_profile("alice")
     assert profile is not None
     with sqlite3.connect(db_path) as connection:
         row = connection.execute(
-            "select trace_id, status, interaction_id, pipeline_times_json, tokens_json, processing_times_json "
-            "from pipeline_metrics"
+            "select trace_id, status, interaction_id, pipeline_times_json, tokens_json, "
+            "processing_times_json, stage_statuses_json, classifier_metadata_json, "
+            "analysis_metadata_json from pipeline_metrics"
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
+    assert json.loads(row[6])["dok_classification"] == "success"
+    classifier_metadata = json.loads(row[7])
+    assert classifier_metadata["dok_source"] == "test"
+    assert classifier_metadata["interaction_type"] == "academic"
+    analysis_metadata = json.loads(row[8])
+    assert analysis_metadata["interaction_status"] == "success"
+    assert analysis_metadata["profile_status"] == "rebuilt"
 
 
 def test_operational_chat_interaction_does_not_rebuild_learning_profile(monkeypatch, tmp_path):
     db_path = _prepare_chat(monkeypatch, tmp_path)
 
     async def fake_answer(question, hits, history, quick_mode=False, subject=None):
         return "Ola", None, "test-model"
 
     monkeypatch.setattr("app.routes.chat.answer_with_groq", fake_answer)
 
@@ -265,42 +273,83 @@ def test_chat_message_records_groq_error_metrics_and_returns_metadata(monkeypatc
     assert row[2] is None
     assert json.loads(row[3])["total"] >= 0
 
 
 def test_chat_message_marks_metrics_when_learning_persistence_fails(monkeypatch, tmp_path):
     db_path = _prepare_chat(monkeypatch, tmp_path)
 
     async def fake_answer(question, hits, history, quick_mode=False, subject=None):
         return "Resposta teste", None, "test-model"
 
-    def fail_interaction(**kwargs):
+    def fail_record(**kwargs):
         raise RuntimeError("database write failed")
 
     monkeypatch.setattr("app.routes.chat.answer_with_groq", fake_answer)
-    monkeypatch.setattr("app.routes.chat.save_student_interaction", fail_interaction)
+    monkeypatch.setattr("app.routes.chat.record_learning_interaction", fail_record)
 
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
 
 
+def test_chat_message_marks_metrics_when_profile_rebuild_fails(monkeypatch, tmp_path):
+    db_path = _prepare_chat(monkeypatch, tmp_path)
+
+    async def fake_answer(question, hits, history, quick_mode=False, subject=None):
+        return "Resposta teste", None, "test-model"
+
+    def fail_rebuild(*args, **kwargs):
+        raise RuntimeError("profile rebuild failed")
+
+    monkeypatch.setattr("app.routes.chat.answer_with_groq", fake_answer)
+    monkeypatch.setattr(
+        learning_store,
+        "rebuild_learning_profile_by_profile_id",
+        fail_rebuild,
+    )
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
+    assert data["answer"] == "Resposta teste"
+    assert data["model"] == "test-model"
+
+    interactions = learning_store.list_student_interactions("alice")
+    assert len(interactions) == 1
+    with sqlite3.connect(db_path) as connection:
+        row = connection.execute(
+            "select status, interaction_id, analysis_metadata_json from pipeline_metrics"
+        ).fetchone()
+    assert row[0] == "persistence_error"
+    assert row[1] == interactions[0]["interaction_id"]
+    analysis_metadata = json.loads(row[2])
+    assert analysis_metadata["interaction_status"] == "success"
+    assert analysis_metadata["profile_status"] == "error"
+
+
 def test_chat_message_records_metrics_when_rag_retrieval_fails(monkeypatch, tmp_path):
     db_path = _prepare_chat(monkeypatch, tmp_path)
 
     async def fake_classify_prompt(message, subject=None):
         return "rag", message
 
     def fail_ensure_store(user_id, subject):
         raise RuntimeError("index unavailable")
 
     monkeypatch.setattr("app.services.question_analysis_service.classify_prompt", fake_classify_prompt)
diff --git a/apps/api/test_learning_recording_service.py b/apps/api/test_learning_recording_service.py
new file mode 100644
index 0000000..f166f10
--- /dev/null
+++ b/apps/api/test_learning_recording_service.py
@@ -0,0 +1,77 @@
+from app.services import learning_store
+from app.services.learning_recording_service import record_learning_interaction
+
+
+def test_operational_interaction_is_persisted_but_does_not_rebuild_profile(tmp_path):
+    learning_store.init_learning_store(tmp_path / "learning.sqlite3")
+    student = learning_store.upsert_student("alice", "alice.sigaa", "Alice", "student", [])
+
+    result = record_learning_interaction(
+        profile_id=student["profile_id"],
+        user_id="alice",
+        chat_id="chat-1",
+        question="Oi",
+        answer="Ola",
+        dok_level=1,
+        dok_confidence=0.6,
+        dok_source="heuristic",
+        dok_methodology_version="webb_dok_cognitive_load_v1",
+        dok_prompt_version=None,
+        dok_classifier_model=None,
+        dok_rationale="recall",
+        interaction_type="operational",
+        interaction_type_confidence=0.9,
+        interaction_type_reason="greeting",
+        learning_eligible=False,
+        theme=None,
+        subject="CALCULO_I",
+        answer_model="test-model",
+        lumia_version="test-version",
+        trace_id="trace-1",
+    )
+
+    assert result.interaction_status == "success"
+    assert result.profile_status == "skipped"
+    assert learning_store.get_student_learning_profile_by_profile_id(student["profile_id"]) is None
+
+
+def test_learning_recording_reports_profile_error_when_rebuild_fails(monkeypatch, tmp_path):
+    learning_store.init_learning_store(tmp_path / "learning.sqlite3")
+    student = learning_store.upsert_student("alice", "alice.sigaa", "Alice", "student", [])
+
+    def fail_rebuild(*args, **kwargs):
+        raise RuntimeError("profile rebuild failed")
+
+    monkeypatch.setattr(
+        learning_store,
+        "rebuild_learning_profile_by_profile_id",
+        fail_rebuild,
+    )
+
+    result = record_learning_interaction(
+        profile_id=student["profile_id"],
+        user_id="alice",
+        chat_id="chat-1",
+        question="O que e derivada?",
+        answer="Resposta",
+        dok_level=1,
+        dok_confidence=0.6,
+        dok_source="heuristic",
+        dok_methodology_version="webb_dok_cognitive_load_v1",
+        dok_prompt_version=None,
+        dok_classifier_model=None,
+        dok_rationale="recall",
+        interaction_type="academic",
+        interaction_type_confidence=0.9,
+        interaction_type_reason="content question",
+        learning_eligible=True,
+        theme="calculo",
+        subject="CALCULO_I",
+        answer_model="test-model",
+        lumia_version="test-version",
+        trace_id="trace-1",
+    )
+
+    assert result.interaction_id is not None
+    assert result.interaction_status == "success"
+    assert result.profile_status == "error"
diff --git a/apps/api/test_pipeline_observer.py b/apps/api/test_pipeline_observer.py
new file mode 100644
index 0000000..2ed5f3e
--- /dev/null
+++ b/apps/api/test_pipeline_observer.py
@@ -0,0 +1,31 @@
+import json
+
+from app.services import learning_store
+from app.services.pipeline_observer import save_pipeline_observation
+
+
+def test_pipeline_observer_persists_profile_stage_and_classifier_metadata(tmp_path):
+    learning_store.init_learning_store(tmp_path / "learning.sqlite3")
+    student = learning_store.upsert_student("alice", "alice.sigaa", "Alice", "student", [])
+
+    metric = save_pipeline_observation(
+        trace_id="trace-1",
+        profile_id=student["profile_id"],
+        interaction_id=None,
+        user_id="alice",
+        chat_id="chat-1",
+        subject="CALCULO_I",
+        pipeline_times={"total": 0.1},
+        tokens={"total_tokens": 1},
+        processing_times={"dok_classification": 0.01},
+        request_status="success",
+        stage_statuses={"dok_classification": "success"},
+        classifier_metadata={"dok_source": "heuristic"},
+        analysis_metadata={"profile_rebuild": "skipped"},
+        model="test-model",
+        lumia_version="test-version",
+    )
+
+    assert metric["profile_id"] == student["profile_id"]
+    assert json.loads(metric["stage_statuses_json"])["dok_classification"] == "success"
+    assert json.loads(metric["classifier_metadata_json"])["dok_source"] == "heuristic"
