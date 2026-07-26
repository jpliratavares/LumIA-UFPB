623da55 fix: update chat pipeline test boundaries
4ce290f refactor: extract chat pipeline service
 apps/api/app/routes/chat.py                 | 319 ++------------------------
 apps/api/app/services/chat_pipeline.py      | 333 ++++++++++++++++++++++++++++
 apps/api/test_chat_learning_pipeline.py     |  52 +++--
 apps/api/test_multitenant_simulated_load.py |  54 ++++-
 apps/api/test_security_permissions.py       |  34 ++-
 5 files changed, 457 insertions(+), 335 deletions(-)
diff --git a/apps/api/app/routes/chat.py b/apps/api/app/routes/chat.py
index 2344cf8..8fa64e5 100644
--- a/apps/api/app/routes/chat.py
+++ b/apps/api/app/routes/chat.py
@@ -1,53 +1,40 @@
 """Rotas de chat."""
-import asyncio
 import logging
-import time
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
-from app.config import LUMIA_VERSION
-from app.services.learning_store import (
-    get_student,
-    upsert_student,
-)
-from app.services.learning_recording_service import record_learning_interaction
-from app.services.llm_service import _estimate_tokens, answer_with_groq
-from app.services.pipeline_observer import save_pipeline_observation
-from app.services.question_analysis_service import analyze_question
-from app.services.questions_service import save_question
+from app.services.chat_pipeline import ChatPipelineCommand, process_chat_message
 from app.services.materials_service import list_subject_files as get_subject_files
 from app.services.rag_service import (
     ensure_store,
-    search,
     get_chat,
     set_chat,
     list_chat_summaries,
     list_subjects,
     invalidate_user,
 )
 from app.services.token_service import (
     check_token_limit,
     get_user_daily_limit,
     get_user_usage_today,
-    increment_user_usage,
 )
 
 logger = logging.getLogger(__name__)
 router = APIRouter(tags=["chat"])
 
 
 def _find_matching_subject(requested: str, available: list) -> str | None:
     if requested in available:
         return requested
     for s in available:
@@ -68,95 +55,20 @@ def _preindex_user(user_id: str) -> None:
     try:
         for subject in list_subjects(user_id):
             try:
                 ensure_store(user_id, subject)
             except Exception as exc:
                 logger.warning("Preindex falhou para %s: %s", subject, exc)
     except Exception as exc:
         logger.warning("Preindex falhou: %s", exc)
 
 
-def _get_or_create_student(user_id: str, subjects: list[str]) -> dict:
-    student = get_student(user_id)
-    if student is not None:
-        return student
-    return upsert_student(
-        student_id=user_id,
-        sigaa_user_id=user_id,
-        name=user_id,
-        role="student",
-        subjects=subjects,
-    )
-
-
-def _save_metrics(
-    trace_id: str,
-    user_id: str,
-    profile_id: str | None,
-    chat_id: str,
-    subject: str,
-    started_at: float,
-    processing_times: dict[str, float],
-    tokens: dict[str, int],
-    status: str,
-    model: str | None,
-    interaction_id: str | None,
-    stage_statuses: dict,
-    classifier_metadata: dict,
-    analysis_metadata: dict,
-) -> None:
-    try:
-        save_pipeline_observation(
-            trace_id=trace_id,
-            user_id=user_id,
-            profile_id=profile_id,
-            chat_id=chat_id,
-            subject=subject,
-            pipeline_times={"total": time.perf_counter() - started_at},
-            tokens=tokens,
-            processing_times=processing_times,
-            request_status=status,
-            stage_statuses=stage_statuses,
-            classifier_metadata=classifier_metadata,
-            analysis_metadata=analysis_metadata,
-            model=model,
-            lumia_version=LUMIA_VERSION,
-            interaction_id=interaction_id,
-        )
-    except Exception as exc:
-        logger.warning("Falha ao salvar metricas do pipeline: %s", exc)
-
-
-def _estimate_pipeline_tokens(
-    question: str,
-    history: list[dict[str, str]],
-    hits: list[dict],
-    answer: str,
-) -> dict[str, int]:
-    question_tokens = _estimate_tokens(question)
-    history_tokens = sum(
-        _estimate_tokens(str(message.get("content", "")))
-        for message in history
-    )
-    context_tokens = sum(_estimate_tokens(str(hit.get("text", ""))) for hit in hits)
-    prompt_tokens = question_tokens + history_tokens + context_tokens
-    answer_tokens = _estimate_tokens(answer)
-    return {
-        "question_tokens": question_tokens,
-        "history_tokens": history_tokens,
-        "context_tokens": context_tokens,
-        "prompt_tokens": prompt_tokens,
-        "answer_tokens": answer_tokens,
-        "total_tokens": prompt_tokens + answer_tokens,
-    }
-
-
 @router.post("/preindex")
 def preindex(
     background_tasks: BackgroundTasks,
     user_id: str = Depends(require_user_id),
 ):
     user_id = validate_path_component(user_id)
     background_tasks.add_task(_preindex_user, user_id)
     return {"status": "ok", "started": True}
 
 
@@ -188,25 +100,26 @@ def get_user_chat(chat_id: str, user_id: str = Depends(require_user_id)):
         "subject": chat["subject"],
         "messages": chat.get("messages", []),
     }
 
 
 @router.get("/subjects/{subject}/files")
 def get_subject_materials(subject: str, user_id: str = Depends(require_user_id)):
     """Lista materiais upados (shared + usuário) para uma matéria. Acesso restrito a usuários autorizados."""
     user_id = validate_path_component(user_id)
     subject = validate_path_component(subject)
-    
-    # Validar se o usuário tem acesso a esta matéria
+
     allowed_subjects = list_subjects(user_id)
+
     def norm(name: str) -> str:
         return name.replace(" ", "_").lower()
+
     if norm(subject) not in [norm(s) for s in allowed_subjects]:
         raise HTTPException(
             status_code=403,
             detail="Acesso negado: você não tem acesso a esta matéria."
         )
 
     files = get_subject_files(user_id, subject)
     return {"files": files}
 
 
@@ -238,230 +151,24 @@ def create_chat(body: CreateChatRequest, user_id: str = Depends(require_user_id)
     set_chat(user_id, chat_id, matching, [])
     return ChatResponse(chat_id=chat_id, subject=matching)
 
 
 @router.post("/chat/{chat_id}/message", response_model=MessageResponse)
 async def send_message(
     chat_id: str,
     body: MessageRequest,
     user_id: str = Depends(require_user_id),
 ):
-    started_at = time.perf_counter()
-    trace_id = str(uuid.uuid4())
-    processing_times: dict[str, float] = {}
-    stage_statuses: dict = {}
-    classifier_metadata: dict = {}
-    student: dict | None = None
     user_id = validate_path_component(user_id)
-
-    can_use, msg = check_token_limit(user_id)
-    if not can_use:
-        raise HTTPException(status_code=429, detail=msg)
-
-    chat = get_chat(user_id, chat_id)
-    if not chat:
-        raise HTTPException(status_code=404, detail="Chat nao encontrado")
-
-    subject = chat["subject"]
-    
-    # Validar se o usuário ainda tem acesso a esta matéria
-    allowed_subjects = list_subjects(user_id)
-    def norm(name: str) -> str:
-        return name.replace(" ", "_").lower()
-    if norm(subject) not in [norm(s) for s in allowed_subjects]:
-        raise HTTPException(
-            status_code=403,
-            detail="Acesso negado: você não tem acesso a esta matéria."
-        )
-
-    logger.info("Chat: processando mensagem para %s/%s", user_id, subject)
-
-    user_msg = {"role": "user", "content": body.message}
-    chat["messages"].append(user_msg)
-    set_chat(user_id, chat_id, subject, chat["messages"])
-
-    # Análise prévia: quick (saudação) vs rag (pergunta de conteúdo)
-    analysis = await analyze_question(body.message, subject, chat["messages"])
-    dok = analysis.dok
-    theme = analysis.theme
-    prompt_tipo = analysis.prompt_type
-    query_expandida = analysis.expanded_query
-    interaction_semantics = analysis.semantics
-    processing_times.update(analysis.processing_times)
-    stage_statuses = dict(analysis.stage_statuses)
-    classifier_metadata = dict(analysis.classifier_metadata)
-
-    if prompt_tipo == "quick":
-        # Resposta rápida sem indexar/buscar
-        hits = []
-        answer_started_at = time.perf_counter()
-        answer, log_msg, model_used = await answer_with_groq(
-            body.message, hits, chat["messages"], quick_mode=True, subject=subject
-        )
-        processing_times["answer_generation"] = time.perf_counter() - answer_started_at
-        logger.info("Chat: resposta quick para %s (modelo: %s)", subject, model_used)
-    else:
-        # RAG: indexar e buscar com query expandida
-        loop = asyncio.get_event_loop()
-        retrieval_started_at = time.perf_counter()
-        try:
-            store, meta = await loop.run_in_executor(None, lambda: ensure_store(user_id, subject))
-            logger.info("Chat: indice pronto para %s - %d chunks", subject, meta.get("chunks", 0))
-
-            hits = await loop.run_in_executor(None, lambda: search(user_id, subject, query_expandida))
-        except Exception as exc:
-            processing_times["retrieval"] = time.perf_counter() - retrieval_started_at
-            _save_metrics(
-                trace_id,
-                user_id,
-                student["profile_id"] if student is not None else None,
-                chat_id,
-                subject,
-                started_at,
-                processing_times,
-                _estimate_pipeline_tokens(body.message, chat["messages"], [], ""),
-                "error",
-                None,
-                None,
-                stage_statuses,
-                classifier_metadata,
-                {
-                    "interaction_status": "skipped",
-                    "profile_status": "skipped",
-                },
-            )
-            logger.exception("Chat: falha no RAG para %s: %s", subject, exc)
-            raise HTTPException(
-                status_code=500,
-                detail="Falha ao recuperar materiais da disciplina",
-            ) from exc
-        processing_times["retrieval"] = time.perf_counter() - retrieval_started_at
-        logger.info("Chat: busca retornou %d hits para %s (query: %s)", len(hits), subject, query_expandida[:50])
-        answer_started_at = time.perf_counter()
-        answer, log_msg, model_used = await answer_with_groq(
-            body.message, hits, chat["messages"], subject=subject
-        )
-        processing_times["answer_generation"] = time.perf_counter() - answer_started_at
-
-    try:
-        student = _get_or_create_student(user_id, allowed_subjects)
-    except Exception as exc:
-        logger.warning("Falha ao criar estudante para o chat: %s", exc)
-        student = None
-
-    tokens = _estimate_pipeline_tokens(body.message, chat["messages"], hits, answer)
-
-    if model_used == "GROQ_ERROR":
-        _save_metrics(
-            trace_id,
-            user_id,
-            student["profile_id"] if student is not None else None,
-            chat_id,
-            subject,
-            started_at,
-            processing_times,
-            tokens,
-            "groq_error",
-            model_used,
-            None,
-            stage_statuses,
-            classifier_metadata,
-            {
-                "interaction_status": "skipped",
-                "profile_status": "skipped",
-            },
-        )
-        logger.warning("Chat: erro Groq para %s; retornando sem fallback", subject)
-        return MessageResponse(
-            answer=answer,
-            hits=[],
-            log=log_msg,
-            model=model_used,
-            dok_level=dok.level,
-            dok_confidence=dok.confidence,
-            theme=theme,
-            trace_id=trace_id,
-        )
-
-    if prompt_tipo != "quick" and interaction_semantics.learning_eligible:
-        try:
-            save_question(user_id, subject, body.message, chat_id, answer)
-        except Exception as exc:
-            logger.warning("Falha ao salvar pergunta: %s", exc)
-
-    assistant_msg = {"role": "assistant", "content": answer}
-    chat["messages"].append(assistant_msg)
-    set_chat(user_id, chat_id, subject, chat["messages"])
-
-    persistence_status = "success"
-    interaction_id = None
-    profile_status = "skipped"
-    interaction_status = "skipped"
-    try:
-        if student is None:
-            student = _get_or_create_student(user_id, allowed_subjects)
-        record_result = record_learning_interaction(
-            profile_id=student["profile_id"],
+    chat_id = validate_path_component(chat_id)
+    result = await process_chat_message(
+        ChatPipelineCommand(
             user_id=user_id,
             chat_id=chat_id,
-            question=body.message,
-            answer=answer,
-            dok_level=dok.level,
-            dok_confidence=dok.confidence,
-            dok_source=dok.source,
-            dok_methodology_version=dok.methodology_version,
-            dok_prompt_version=dok.prompt_version,
-            dok_classifier_model=dok.classifier_model,
-            dok_rationale=dok.rationale,
-            theme=theme,
-            subject=subject,
-            answer_model=model_used,
-            lumia_version=LUMIA_VERSION,
-            trace_id=trace_id,
-            interaction_type=interaction_semantics.kind,
-            interaction_type_confidence=interaction_semantics.confidence,
-            interaction_type_reason=interaction_semantics.reason,
-            learning_eligible=interaction_semantics.learning_eligible,
+            message=body.message,
         )
-        interaction_id = record_result.interaction_id
-        interaction_status = record_result.interaction_status
-        profile_status = record_result.profile_status
-        if interaction_status != "success" or profile_status == "error":
-            persistence_status = "persistence_error"
-    except Exception as exc:
-        persistence_status = "persistence_error"
-        logger.warning("Falha ao persistir aprendizagem do chat: %s", exc)
-    finally:
-        _save_metrics(
-            trace_id,
-            user_id,
-            student["profile_id"] if student is not None else None,
-            chat_id,
-            subject,
-            started_at,
-            processing_times,
-            tokens,
-            persistence_status,
-            model_used,
-            interaction_id,
-            stage_statuses,
-            classifier_metadata,
-            {
-                "interaction_status": interaction_status,
-                "profile_status": profile_status,
-            },
-        )
-
-    logger.info("Chat: resposta enviada para %s (modelo: %s)", subject, model_used)
-    increment_user_usage(user_id)
-
-    hit_models = [Hit(text=h["text"], source=h["source"], score=h.get("score")) for h in hits]
-    return MessageResponse(
-        answer=answer,
-        hits=hit_models,
-        log=log_msg,
-        model=model_used,
-        dok_level=dok.level,
-        dok_confidence=dok.confidence,
-        theme=theme,
-        trace_id=trace_id,
     )
+    hit_models = [
+        Hit(text=h["text"], source=h["source"], score=h.get("score"))
+        for h in result["hits"]
+    ]
+    return MessageResponse(**{**result, "hits": hit_models})
diff --git a/apps/api/app/services/chat_pipeline.py b/apps/api/app/services/chat_pipeline.py
new file mode 100644
index 0000000..1a4dcbf
--- /dev/null
+++ b/apps/api/app/services/chat_pipeline.py
@@ -0,0 +1,333 @@
+"""Chat message pipeline orchestration."""
+import asyncio
+from dataclasses import dataclass
+import logging
+import time
+import uuid
+
+from fastapi import HTTPException
+
+from app.config import LUMIA_VERSION
+from app.services.learning_store import (
+    get_student,
+    upsert_student,
+)
+from app.services.learning_recording_service import record_learning_interaction
+from app.services.llm_service import _estimate_tokens, answer_with_groq
+from app.services.pipeline_observer import save_pipeline_observation
+from app.services.question_analysis_service import analyze_question
+from app.services.questions_service import save_question
+from app.services.rag_service import (
+    ensure_store,
+    search,
+    get_chat,
+    set_chat,
+    list_subjects,
+)
+from app.services.token_service import (
+    check_token_limit,
+    increment_user_usage,
+)
+
+logger = logging.getLogger(__name__)
+
+
+@dataclass(frozen=True)
+class ChatPipelineCommand:
+    user_id: str
+    chat_id: str
+    message: str
+
+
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
+    profile_id: str | None,
+    chat_id: str,
+    subject: str,
+    started_at: float,
+    processing_times: dict[str, float],
+    tokens: dict[str, int],
+    status: str,
+    model: str | None,
+    interaction_id: str | None,
+    stage_statuses: dict,
+    classifier_metadata: dict,
+    analysis_metadata: dict,
+) -> None:
+    try:
+        save_pipeline_observation(
+            trace_id=trace_id,
+            user_id=user_id,
+            profile_id=profile_id,
+            chat_id=chat_id,
+            subject=subject,
+            pipeline_times={"total": time.perf_counter() - started_at},
+            tokens=tokens,
+            processing_times=processing_times,
+            request_status=status,
+            stage_statuses=stage_statuses,
+            classifier_metadata=classifier_metadata,
+            analysis_metadata=analysis_metadata,
+            model=model,
+            lumia_version=LUMIA_VERSION,
+            interaction_id=interaction_id,
+        )
+    except Exception as exc:
+        logger.warning("Falha ao salvar metricas do pipeline: %s", exc)
+
+
+def _estimate_pipeline_tokens(
+    question: str,
+    history: list[dict[str, str]],
+    hits: list[dict],
+    answer: str,
+) -> dict[str, int]:
+    question_tokens = _estimate_tokens(question)
+    history_tokens = sum(
+        _estimate_tokens(str(message.get("content", "")))
+        for message in history
+    )
+    context_tokens = sum(_estimate_tokens(str(hit.get("text", ""))) for hit in hits)
+    prompt_tokens = question_tokens + history_tokens + context_tokens
+    answer_tokens = _estimate_tokens(answer)
+    return {
+        "question_tokens": question_tokens,
+        "history_tokens": history_tokens,
+        "context_tokens": context_tokens,
+        "prompt_tokens": prompt_tokens,
+        "answer_tokens": answer_tokens,
+        "total_tokens": prompt_tokens + answer_tokens,
+    }
+
+
+async def process_chat_message(command: ChatPipelineCommand) -> dict:
+    started_at = time.perf_counter()
+    trace_id = str(uuid.uuid4())
+    processing_times: dict[str, float] = {}
+    stage_statuses: dict = {}
+    classifier_metadata: dict = {}
+    student: dict | None = None
+
+    can_use, msg = check_token_limit(command.user_id)
+    if not can_use:
+        raise HTTPException(status_code=429, detail=msg)
+
+    chat = get_chat(command.user_id, command.chat_id)
+    if not chat:
+        raise HTTPException(status_code=404, detail="Chat nao encontrado")
+
+    subject = chat["subject"]
+
+    allowed_subjects = list_subjects(command.user_id)
+
+    def norm(name: str) -> str:
+        return name.replace(" ", "_").lower()
+
+    if norm(subject) not in [norm(s) for s in allowed_subjects]:
+        raise HTTPException(
+            status_code=403,
+            detail="Acesso negado: você não tem acesso a esta matéria."
+        )
+
+    logger.info("Chat: processando mensagem para %s/%s", command.user_id, subject)
+
+    user_msg = {"role": "user", "content": command.message}
+    chat["messages"].append(user_msg)
+    set_chat(command.user_id, command.chat_id, subject, chat["messages"])
+
+    analysis = await analyze_question(command.message, subject, chat["messages"])
+    dok = analysis.dok
+    theme = analysis.theme
+    prompt_tipo = analysis.prompt_type
+    query_expandida = analysis.expanded_query
+    interaction_semantics = analysis.semantics
+    processing_times.update(analysis.processing_times)
+    stage_statuses = dict(analysis.stage_statuses)
+    classifier_metadata = dict(analysis.classifier_metadata)
+
+    if prompt_tipo == "quick":
+        hits = []
+        answer_started_at = time.perf_counter()
+        answer, log_msg, model_used = await answer_with_groq(
+            command.message, hits, chat["messages"], quick_mode=True, subject=subject
+        )
+        processing_times["answer_generation"] = time.perf_counter() - answer_started_at
+        logger.info("Chat: resposta quick para %s (modelo: %s)", subject, model_used)
+    else:
+        loop = asyncio.get_event_loop()
+        retrieval_started_at = time.perf_counter()
+        try:
+            store, meta = await loop.run_in_executor(None, lambda: ensure_store(command.user_id, subject))
+            logger.info("Chat: indice pronto para %s - %d chunks", subject, meta.get("chunks", 0))
+
+            hits = await loop.run_in_executor(None, lambda: search(command.user_id, subject, query_expandida))
+        except Exception as exc:
+            processing_times["retrieval"] = time.perf_counter() - retrieval_started_at
+            _save_metrics(
+                trace_id,
+                command.user_id,
+                student["profile_id"] if student is not None else None,
+                command.chat_id,
+                subject,
+                started_at,
+                processing_times,
+                _estimate_pipeline_tokens(command.message, chat["messages"], [], ""),
+                "error",
+                None,
+                None,
+                stage_statuses,
+                classifier_metadata,
+                {
+                    "interaction_status": "skipped",
+                    "profile_status": "skipped",
+                },
+            )
+            logger.exception("Chat: falha no RAG para %s: %s", subject, exc)
+            raise HTTPException(
+                status_code=500,
+                detail="Falha ao recuperar materiais da disciplina",
+            ) from exc
+        processing_times["retrieval"] = time.perf_counter() - retrieval_started_at
+        logger.info("Chat: busca retornou %d hits para %s (query: %s)", len(hits), subject, query_expandida[:50])
+        answer_started_at = time.perf_counter()
+        answer, log_msg, model_used = await answer_with_groq(
+            command.message, hits, chat["messages"], subject=subject
+        )
+        processing_times["answer_generation"] = time.perf_counter() - answer_started_at
+
+    try:
+        student = _get_or_create_student(command.user_id, allowed_subjects)
+    except Exception as exc:
+        logger.warning("Falha ao criar estudante para o chat: %s", exc)
+        student = None
+
+    tokens = _estimate_pipeline_tokens(command.message, chat["messages"], hits, answer)
+
+    if model_used == "GROQ_ERROR":
+        _save_metrics(
+            trace_id,
+            command.user_id,
+            student["profile_id"] if student is not None else None,
+            command.chat_id,
+            subject,
+            started_at,
+            processing_times,
+            tokens,
+            "groq_error",
+            model_used,
+            None,
+            stage_statuses,
+            classifier_metadata,
+            {
+                "interaction_status": "skipped",
+                "profile_status": "skipped",
+            },
+        )
+        logger.warning("Chat: erro Groq para %s; retornando sem fallback", subject)
+        return {
+            "answer": answer,
+            "hits": [],
+            "log": log_msg,
+            "model": model_used,
+            "dok_level": dok.level,
+            "dok_confidence": dok.confidence,
+            "theme": theme,
+            "trace_id": trace_id,
+        }
+
+    if prompt_tipo != "quick" and interaction_semantics.learning_eligible:
+        try:
+            save_question(command.user_id, subject, command.message, command.chat_id, answer)
+        except Exception as exc:
+            logger.warning("Falha ao salvar pergunta: %s", exc)
+
+    assistant_msg = {"role": "assistant", "content": answer}
+    chat["messages"].append(assistant_msg)
+    set_chat(command.user_id, command.chat_id, subject, chat["messages"])
+
+    persistence_status = "success"
+    interaction_id = None
+    profile_status = "skipped"
+    interaction_status = "skipped"
+    try:
+        if student is None:
+            student = _get_or_create_student(command.user_id, allowed_subjects)
+        record_result = record_learning_interaction(
+            profile_id=student["profile_id"],
+            user_id=command.user_id,
+            chat_id=command.chat_id,
+            question=command.message,
+            answer=answer,
+            dok_level=dok.level,
+            dok_confidence=dok.confidence,
+            dok_source=dok.source,
+            dok_methodology_version=dok.methodology_version,
+            dok_prompt_version=dok.prompt_version,
+            dok_classifier_model=dok.classifier_model,
+            dok_rationale=dok.rationale,
+            theme=theme,
+            subject=subject,
+            answer_model=model_used,
+            lumia_version=LUMIA_VERSION,
+            trace_id=trace_id,
+            interaction_type=interaction_semantics.kind,
+            interaction_type_confidence=interaction_semantics.confidence,
+            interaction_type_reason=interaction_semantics.reason,
+            learning_eligible=interaction_semantics.learning_eligible,
+        )
+        interaction_id = record_result.interaction_id
+        interaction_status = record_result.interaction_status
+        profile_status = record_result.profile_status
+        if interaction_status != "success" or profile_status == "error":
+            persistence_status = "persistence_error"
+    except Exception as exc:
+        persistence_status = "persistence_error"
+        logger.warning("Falha ao persistir aprendizagem do chat: %s", exc)
+    finally:
+        _save_metrics(
+            trace_id,
+            command.user_id,
+            student["profile_id"] if student is not None else None,
+            command.chat_id,
+            subject,
+            started_at,
+            processing_times,
+            tokens,
+            persistence_status,
+            model_used,
+            interaction_id,
+            stage_statuses,
+            classifier_metadata,
+            {
+                "interaction_status": interaction_status,
+                "profile_status": profile_status,
+            },
+        )
+
+    logger.info("Chat: resposta enviada para %s (modelo: %s)", subject, model_used)
+    increment_user_usage(command.user_id)
+
+    return {
+        "answer": answer,
+        "hits": hits,
+        "log": log_msg,
+        "model": model_used,
+        "dok_level": dok.level,
+        "dok_confidence": dok.confidence,
+        "theme": theme,
+        "trace_id": trace_id,
+    }
diff --git a/apps/api/test_chat_learning_pipeline.py b/apps/api/test_chat_learning_pipeline.py
index e7df1df..910c432 100644
--- a/apps/api/test_chat_learning_pipeline.py
+++ b/apps/api/test_chat_learning_pipeline.py
@@ -16,50 +16,70 @@ def _prepare_chat(monkeypatch, tmp_path, create_student=True):
             student_id="alice",
             sigaa_user_id="alice",
             name="Alice",
             role="student",
             subjects=["CALCULO_I"],
         )
     monkeypatch.setattr(rag_service, "DATA_DIR", tmp_path)
     monkeypatch.setattr(rag_service, "_chats", {})
     rag_service.set_chat("alice", "chat-1", "CALCULO_I", [])
 
-    monkeypatch.setattr("app.routes.chat.check_token_limit", lambda user_id: (True, "ok"))
-    monkeypatch.setattr("app.routes.chat.increment_user_usage", lambda user_id: None)
-    monkeypatch.setattr("app.routes.chat.list_subjects", lambda user_id: ["CALCULO_I"])
+    monkeypatch.setattr("app.services.chat_pipeline.check_token_limit", lambda user_id: (True, "ok"))
+    monkeypatch.setattr("app.services.chat_pipeline.increment_user_usage", lambda user_id: None)
+    monkeypatch.setattr("app.services.chat_pipeline.list_subjects", lambda user_id: ["CALCULO_I"])
 
     async def fake_classify_prompt(message, subject=None):
         return "quick", message
 
     async def fake_classify_dok(message, subject=None):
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
 
 
+def test_chat_pipeline_extraction_preserves_public_response_shape(monkeypatch, tmp_path):
+    _prepare_chat(monkeypatch, tmp_path)
+
+    async def fake_answer(question, hits, history, quick_mode=False, subject=None):
+        return "Resposta teste", None, "test-model"
+
+    monkeypatch.setattr("app.services.chat_pipeline.answer_with_groq", fake_answer)
+
+    response = TestClient(app).post(
+        "/chat/chat-1/message",
+        headers={"X-User-Id": "alice"},
+        json={"message": "O que e derivada?"},
+    )
+
+    assert response.status_code == 200
+    assert set(response.json()).issuperset(
+        {"answer", "hits", "log", "model", "dok_level", "dok_confidence", "theme", "trace_id"}
+    )
+
+
 def test_chat_message_persists_dok_interaction_profile_and_metrics(monkeypatch, tmp_path):
     db_path = _prepare_chat(monkeypatch, tmp_path)
 
     async def fake_answer(question, hits, history, quick_mode=False, subject=None):
         return "Resposta teste", None, "test-model"
 
-    monkeypatch.setattr("app.routes.chat.answer_with_groq", fake_answer)
+    monkeypatch.setattr("app.services.chat_pipeline.answer_with_groq", fake_answer)
 
     client = TestClient(app)
     response = client.post(
         "/chat/chat-1/message",
         headers={"X-User-Id": "alice"},
         json={"message": "O que e derivada?"},
     )
 
     assert response.status_code == 200
     data = response.json()
@@ -104,21 +124,21 @@ def test_chat_message_persists_dok_interaction_profile_and_metrics(monkeypatch,
     assert analysis_metadata["interaction_status"] == "success"
     assert analysis_metadata["profile_status"] == "rebuilt"
 
 
 def test_operational_chat_interaction_does_not_rebuild_learning_profile(monkeypatch, tmp_path):
     db_path = _prepare_chat(monkeypatch, tmp_path)
 
     async def fake_answer(question, hits, history, quick_mode=False, subject=None):
         return "Ola", None, "test-model"
 
-    monkeypatch.setattr("app.routes.chat.answer_with_groq", fake_answer)
+    monkeypatch.setattr("app.services.chat_pipeline.answer_with_groq", fake_answer)
 
     response = TestClient(app).post(
         "/chat/chat-1/message",
         headers={"X-User-Id": "alice"},
         json={"message": "Oi, tudo bem?"},
     )
 
     assert response.status_code == 200
     interactions = learning_store.list_student_interactions("alice")
     assert len(interactions) == 1
@@ -134,21 +154,21 @@ def test_operational_chat_interaction_does_not_rebuild_learning_profile(monkeypa
 
 
 def test_operational_interaction_is_excluded_from_later_academic_profile_rebuild(
     monkeypatch, tmp_path
 ):
     _prepare_chat(monkeypatch, tmp_path)
 
     async def fake_answer(question, hits, history, quick_mode=False, subject=None):
         return "Resposta teste", None, "test-model"
 
-    monkeypatch.setattr("app.routes.chat.answer_with_groq", fake_answer)
+    monkeypatch.setattr("app.services.chat_pipeline.answer_with_groq", fake_answer)
 
     client = TestClient(app)
     operational = client.post(
         "/chat/chat-1/message",
         headers={"X-User-Id": "alice"},
         json={"message": "Oi, tudo bem?"},
     )
     academic = client.post(
         "/chat/chat-1/message",
         headers={"X-User-Id": "alice"},
@@ -176,25 +196,25 @@ def test_operational_rag_message_does_not_feed_question_analytics(monkeypatch, t
     def fake_ensure_store(user_id, subject):
         return object(), {"chunks": 1}
 
     def fake_search(user_id, subject, query):
         return []
 
     async def fake_answer(question, hits, history, quick_mode=False, subject=None):
         return "Verifique seus materiais no menu.", None, "test-model"
 
     monkeypatch.setattr("app.services.question_analysis_service.classify_prompt", fake_classify_prompt)
-    monkeypatch.setattr("app.routes.chat.ensure_store", fake_ensure_store)
-    monkeypatch.setattr("app.routes.chat.search", fake_search)
-    monkeypatch.setattr("app.routes.chat.answer_with_groq", fake_answer)
+    monkeypatch.setattr("app.services.chat_pipeline.ensure_store", fake_ensure_store)
+    monkeypatch.setattr("app.services.chat_pipeline.search", fake_search)
+    monkeypatch.setattr("app.services.chat_pipeline.answer_with_groq", fake_answer)
     monkeypatch.setattr(
-        "app.routes.chat.save_question",
+        "app.services.chat_pipeline.save_question",
         lambda *args, **kwargs: saved_questions.append((args, kwargs)),
     )
 
     response = TestClient(app).post(
         "/chat/chat-1/message",
         headers={"X-User-Id": "alice"},
         json={"message": "Nao consigo acessar o material de CALCULO_I"},
     )
 
     assert response.status_code == 200
@@ -220,40 +240,40 @@ def test_live_chat_profile_uses_complete_interaction_history(monkeypatch, tmp_pa
             subject="CALCULO_I",
             model="test-model",
             lumia_version="test-version",
             trace_id=f"trace-{index}",
             timestamp=float(index),
         )
 
     async def fake_answer(question, hits, history, quick_mode=False, subject=None):
         return "Resposta teste", None, "test-model"
 
-    monkeypatch.setattr("app.routes.chat.answer_with_groq", fake_answer)
+    monkeypatch.setattr("app.services.chat_pipeline.answer_with_groq", fake_answer)
 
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
 
-    monkeypatch.setattr("app.routes.chat.answer_with_groq", fake_answer)
+    monkeypatch.setattr("app.services.chat_pipeline.answer_with_groq", fake_answer)
 
     client = TestClient(app)
     response = client.post(
         "/chat/chat-1/message",
         headers={"X-User-Id": "alice"},
         json={"message": "O que e derivada?"},
     )
 
     assert response.status_code == 200
     data = response.json()
@@ -276,22 +296,22 @@ def test_chat_message_records_groq_error_metrics_and_returns_metadata(monkeypatc
 
 def test_chat_message_marks_metrics_when_learning_persistence_fails(monkeypatch, tmp_path):
     db_path = _prepare_chat(monkeypatch, tmp_path)
 
     async def fake_answer(question, hits, history, quick_mode=False, subject=None):
         return "Resposta teste", None, "test-model"
 
     def fail_record(**kwargs):
         raise RuntimeError("database write failed")
 
-    monkeypatch.setattr("app.routes.chat.answer_with_groq", fake_answer)
-    monkeypatch.setattr("app.routes.chat.record_learning_interaction", fail_record)
+    monkeypatch.setattr("app.services.chat_pipeline.answer_with_groq", fake_answer)
+    monkeypatch.setattr("app.services.chat_pipeline.record_learning_interaction", fail_record)
 
     client = TestClient(app)
     response = client.post(
         "/chat/chat-1/message",
         headers={"X-User-Id": "alice"},
         json={"message": "O que e derivada?"},
     )
 
     assert response.status_code == 200
     with sqlite3.connect(db_path) as connection:
@@ -304,21 +324,21 @@ def test_chat_message_marks_metrics_when_learning_persistence_fails(monkeypatch,
 
 def test_chat_message_marks_metrics_when_profile_rebuild_fails(monkeypatch, tmp_path):
     db_path = _prepare_chat(monkeypatch, tmp_path)
 
     async def fake_answer(question, hits, history, quick_mode=False, subject=None):
         return "Resposta teste", None, "test-model"
 
     def fail_rebuild(*args, **kwargs):
         raise RuntimeError("profile rebuild failed")
 
-    monkeypatch.setattr("app.routes.chat.answer_with_groq", fake_answer)
+    monkeypatch.setattr("app.services.chat_pipeline.answer_with_groq", fake_answer)
     monkeypatch.setattr(
         learning_store,
         "rebuild_learning_profile_by_profile_id",
         fail_rebuild,
     )
 
     client = TestClient(app)
     response = client.post(
         "/chat/chat-1/message",
         headers={"X-User-Id": "alice"},
@@ -346,21 +366,21 @@ def test_chat_message_marks_metrics_when_profile_rebuild_fails(monkeypatch, tmp_
 def test_chat_message_records_metrics_when_rag_retrieval_fails(monkeypatch, tmp_path):
     db_path = _prepare_chat(monkeypatch, tmp_path)
 
     async def fake_classify_prompt(message, subject=None):
         return "rag", message
 
     def fail_ensure_store(user_id, subject):
         raise RuntimeError("index unavailable")
 
     monkeypatch.setattr("app.services.question_analysis_service.classify_prompt", fake_classify_prompt)
-    monkeypatch.setattr("app.routes.chat.ensure_store", fail_ensure_store)
+    monkeypatch.setattr("app.services.chat_pipeline.ensure_store", fail_ensure_store)
 
     client = TestClient(app)
     response = client.post(
         "/chat/chat-1/message",
         headers={"X-User-Id": "alice"},
         json={"message": "Explique integrais"},
     )
 
     assert response.status_code == 500
     with sqlite3.connect(db_path) as connection:
diff --git a/apps/api/test_multitenant_simulated_load.py b/apps/api/test_multitenant_simulated_load.py
index aaa6bb0..957e0b4 100644
--- a/apps/api/test_multitenant_simulated_load.py
+++ b/apps/api/test_multitenant_simulated_load.py
@@ -1,20 +1,20 @@
 import sys
 import types
 from concurrent.futures import ThreadPoolExecutor, as_completed
 from datetime import datetime
 
 from fastapi.testclient import TestClient
 
 from app import main as app_main
-from app.routes import chat as chat_routes
 from app.schemas import SigaaLoginRequest
+from app.services.dok_service import DOKClassification
 from app.services import rag_service, token_service
 
 
 TENANT_COUNT = 30
 
 
 def test_30_simulated_tenants_login_chat_and_ask_questions_concurrently(
     monkeypatch,
     tmp_path,
 ):
@@ -40,57 +40,95 @@ def test_30_simulated_tenants_login_chat_and_ask_questions_concurrently(
 
     def fake_sigaa_login(body: SigaaLoginRequest, mode: str = "login"):
         return {
             "user_name": f"Aluno {body.user_id}",
             "courses": [subjects_by_user[body.user_id]],
         }
 
     async def fake_classify_prompt(message: str, subject: str):
         return "rag", f"{subject}: {message}"
 
+    async def fake_classify_dok(message: str, subject: str):
+        return DOKClassification(
+            level=1,
+            confidence=0.8,
+            rationale="tenant isolation test classification",
+            source="test",
+            methodology_version="test",
+            prompt_version="test",
+            classifier_model="test",
+        )
+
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
-    monkeypatch.setattr(chat_routes, "classify_prompt", fake_classify_prompt)
-    monkeypatch.setattr(chat_routes, "answer_with_groq", fake_answer_with_groq)
     monkeypatch.setattr(
-        chat_routes,
-        "ensure_store",
+        "app.services.question_analysis_service.classify_prompt",
+        fake_classify_prompt,
+    )
+    monkeypatch.setattr(
+        "app.services.question_analysis_service.classify_dok",
+        fake_classify_dok,
+    )
+    monkeypatch.setattr(
+        "app.services.chat_pipeline.answer_with_groq",
+        fake_answer_with_groq,
+    )
+    monkeypatch.setattr(
+        "app.services.chat_pipeline.ensure_store",
         lambda user_id, subject: (object(), {"docs": 1, "chunks": 1}),
     )
     monkeypatch.setattr(
-        chat_routes,
-        "search",
+        "app.services.chat_pipeline.search",
         lambda user_id, subject, query: [
             {
                 "text": f"Hit isolated for {user_id}/{subject}",
                 "source": f"{user_id}/{subject}/material.txt",
                 "score": 0.99,
             }
         ],
     )
-    monkeypatch.setattr(chat_routes, "save_question", lambda *args, **kwargs: None)
+    monkeypatch.setattr(
+        "app.services.chat_pipeline.save_question",
+        lambda *args, **kwargs: None,
+    )
+    monkeypatch.setattr(
+        "app.services.chat_pipeline._get_or_create_student",
+        lambda user_id, subjects: {"profile_id": f"profile-{user_id}"},
+    )
+    monkeypatch.setattr(
+        "app.services.chat_pipeline.record_learning_interaction",
+        lambda *args, **kwargs: types.SimpleNamespace(
+            interaction_id="interaction-test",
+            interaction_status="success",
+            profile_status="success",
+        ),
+    )
+    monkeypatch.setattr(
+        "app.services.chat_pipeline.save_pipeline_observation",
+        lambda *args, **kwargs: None,
+    )
 
     def run_user_flow(user: str):
         subject = subjects_by_user[user]
         client = TestClient(app_main.app)
 
         login_response = client.post(
             "/sigaa/login",
             json={
                 "user_id": user,
                 "username": f"{user}.sigaa",
diff --git a/apps/api/test_security_permissions.py b/apps/api/test_security_permissions.py
index edaf7c0..c98685f 100644
--- a/apps/api/test_security_permissions.py
+++ b/apps/api/test_security_permissions.py
@@ -1,19 +1,19 @@
 import json
 
 import pytest
 from fastapi import HTTPException
 from fastapi.testclient import TestClient
 
 from app import security
 from app.services import rag_service
-from app.routes import chat as chat_routes
+from app.services.dok_service import DOKClassification
 from app.main import app
 
 
 def test_admin_or_uploader_allows_professor(monkeypatch):
     monkeypatch.setattr(security, "decode_token", lambda token: "docente.teste")
 
     def fake_is_professor_of(user_id, subject=None):
         return user_id == "docente.teste"
 
     monkeypatch.setattr(
@@ -105,30 +105,54 @@ def test_chat_message_endpoint_enforces_permissions(monkeypatch, tmp_path):
     (tmp_path / "shared" / "ALGEBRA_LINEAR").mkdir(parents=True)
 
     # Mocking DATA_DIR
     monkeypatch.setattr(rag_service, "DATA_DIR", tmp_path)
 
     # Mock get_chat and set_chat to bypass disk read/write for chat metadata
     fake_chats = {
         "chat_calculo": {"subject": "CALCULO_I", "messages": []},
         "chat_algebra": {"subject": "ALGEBRA_LINEAR", "messages": []}
     }
-    monkeypatch.setattr(chat_routes, "get_chat", lambda uid, cid: fake_chats.get(cid))
-    monkeypatch.setattr(chat_routes, "set_chat", lambda uid, cid, subj, msgs: None)
+    monkeypatch.setattr(
+        "app.services.chat_pipeline.get_chat",
+        lambda uid, cid: fake_chats.get(cid),
+    )
+    monkeypatch.setattr(
+        "app.services.chat_pipeline.set_chat",
+        lambda uid, cid, subj, msgs: None,
+    )
     async def fake_classify(msg, subject=None):
         return "quick", ""
 
-    monkeypatch.setattr("app.routes.chat.classify_prompt", fake_classify)
+    async def fake_classify_dok(msg, subject=None):
+        return DOKClassification(
+            level=1,
+            confidence=0.8,
+            rationale="permission test classification",
+            source="test",
+            methodology_version="test",
+            prompt_version="test",
+            classifier_model="test",
+        )
+
+    monkeypatch.setattr(
+        "app.services.question_analysis_service.classify_prompt",
+        fake_classify,
+    )
+    monkeypatch.setattr(
+        "app.services.question_analysis_service.classify_dok",
+        fake_classify_dok,
+    )
     
     async def fake_answer(*args, **kwargs):
         return "fake answer", "log", "model"
-    monkeypatch.setattr("app.routes.chat.answer_with_groq", fake_answer)
+    monkeypatch.setattr("app.services.chat_pipeline.answer_with_groq", fake_answer)
 
     client = TestClient(app)
 
     # Student sends message to chat of enrolled subject -> success (200)
     response = client.post("/chat/chat_calculo/message", json={"message": "Olá"}, headers={"X-User-Id": "aluno1"})
     assert response.status_code == 200
 
     # Student sends message to chat of non-enrolled subject -> forbidden (403)
     response = client.post("/chat/chat_algebra/message", json={"message": "Olá"}, headers={"X-User-Id": "aluno1"})
     assert response.status_code == 403
