"""Rotas de chat."""
import asyncio
import logging
import time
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
from app.config import LUMIA_VERSION
from app.services.learning_store import (
    get_student,
    upsert_student,
)
from app.services.learning_recording_service import record_learning_interaction
from app.services.llm_service import _estimate_tokens, answer_with_groq
from app.services.pipeline_observer import save_pipeline_observation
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
    invalidate_user,
)
from app.services.token_service import (
    check_token_limit,
    get_user_daily_limit,
    get_user_usage_today,
    increment_user_usage,
)

logger = logging.getLogger(__name__)
router = APIRouter(tags=["chat"])


def _find_matching_subject(requested: str, available: list) -> str | None:
    if requested in available:
        return requested
    for s in available:
        if s.lower() == requested.lower():
            return s

    def norm(name: str) -> str:
        return "".join(c for c in name.lower() if c.isalnum())

    rn = norm(requested)
    for s in available:
        if norm(s) == rn:
            return s
    return None


def _preindex_user(user_id: str) -> None:
    try:
        for subject in list_subjects(user_id):
            try:
                ensure_store(user_id, subject)
            except Exception as exc:
                logger.warning("Preindex falhou para %s: %s", subject, exc)
    except Exception as exc:
        logger.warning("Preindex falhou: %s", exc)


def _get_or_create_student(user_id: str, subjects: list[str]) -> dict:
    student = get_student(user_id)
    if student is not None:
        return student
    return upsert_student(
        student_id=user_id,
        sigaa_user_id=user_id,
        name=user_id,
        role="student",
        subjects=subjects,
    )


def _save_metrics(
    trace_id: str,
    user_id: str,
    profile_id: str | None,
    chat_id: str,
    subject: str,
    started_at: float,
    processing_times: dict[str, float],
    tokens: dict[str, int],
    status: str,
    model: str | None,
    interaction_id: str | None,
    stage_statuses: dict,
    classifier_metadata: dict,
    analysis_metadata: dict,
) -> None:
    try:
        save_pipeline_observation(
            trace_id=trace_id,
            user_id=user_id,
            profile_id=profile_id,
            chat_id=chat_id,
            subject=subject,
            pipeline_times={"total": time.perf_counter() - started_at},
            tokens=tokens,
            processing_times=processing_times,
            request_status=status,
            stage_statuses=stage_statuses,
            classifier_metadata=classifier_metadata,
            analysis_metadata=analysis_metadata,
            model=model,
            lumia_version=LUMIA_VERSION,
            interaction_id=interaction_id,
        )
    except Exception as exc:
        logger.warning("Falha ao salvar metricas do pipeline: %s", exc)


def _estimate_pipeline_tokens(
    question: str,
    history: list[dict[str, str]],
    hits: list[dict],
    answer: str,
) -> dict[str, int]:
    question_tokens = _estimate_tokens(question)
    history_tokens = sum(
        _estimate_tokens(str(message.get("content", "")))
        for message in history
    )
    context_tokens = sum(_estimate_tokens(str(hit.get("text", ""))) for hit in hits)
    prompt_tokens = question_tokens + history_tokens + context_tokens
    answer_tokens = _estimate_tokens(answer)
    return {
        "question_tokens": question_tokens,
        "history_tokens": history_tokens,
        "context_tokens": context_tokens,
        "prompt_tokens": prompt_tokens,
        "answer_tokens": answer_tokens,
        "total_tokens": prompt_tokens + answer_tokens,
    }


@router.post("/preindex")
def preindex(
    background_tasks: BackgroundTasks,
    user_id: str = Depends(require_user_id),
):
    user_id = validate_path_component(user_id)
    background_tasks.add_task(_preindex_user, user_id)
    return {"status": "ok", "started": True}


@router.get("/subjects")
def get_subjects(user_id: str = Depends(require_user_id)):
    user_id = validate_path_component(user_id)
    return {"subjects": list_subjects(user_id)}


@router.get("/chats", response_model=list[ChatSummary])
def list_user_chats(
    subject: str | None = Query(default=None),
    user_id: str = Depends(require_user_id),
):
    user_id = validate_path_component(user_id)
    subject = validate_path_component(subject) if subject else None
    return list_chat_summaries(user_id, subject=subject)


@router.get("/chat/{chat_id}", response_model=ChatDetail)
def get_user_chat(chat_id: str, user_id: str = Depends(require_user_id)):
    user_id = validate_path_component(user_id)
    chat_id = validate_path_component(chat_id)
    chat = get_chat(user_id, chat_id)
    if not chat:
        raise HTTPException(status_code=404, detail="Chat nao encontrado")
    return {
        "chat_id": chat_id,
        "subject": chat["subject"],
        "messages": chat.get("messages", []),
    }


@router.get("/subjects/{subject}/files")
def get_subject_materials(subject: str, user_id: str = Depends(require_user_id)):
    """Lista materiais upados (shared + usuário) para uma matéria. Acesso restrito a usuários autorizados."""
    user_id = validate_path_component(user_id)
    subject = validate_path_component(subject)
    
    # Validar se o usuário tem acesso a esta matéria
    allowed_subjects = list_subjects(user_id)
    def norm(name: str) -> str:
        return name.replace(" ", "_").lower()
    if norm(subject) not in [norm(s) for s in allowed_subjects]:
        raise HTTPException(
            status_code=403,
            detail="Acesso negado: você não tem acesso a esta matéria."
        )

    files = get_subject_files(user_id, subject)
    return {"files": files}


@router.get("/api/user/token-info")
def get_user_token_info(user_id: str = Depends(require_user_id)):
    user_id = validate_path_component(user_id)
    daily_limit = get_user_daily_limit(user_id)
    usage_today = get_user_usage_today(user_id)
    can_use, message = check_token_limit(user_id)
    return {
        "user_id": user_id,
        "daily_limit": daily_limit,
        "usage_today": usage_today,
        "can_use": can_use,
        "message": message,
        "remaining": max(0, daily_limit - usage_today),
    }


@router.post("/chat", response_model=ChatResponse)
def create_chat(body: CreateChatRequest, user_id: str = Depends(require_user_id)):
    user_id = validate_path_component(user_id)
    subjects = list_subjects(user_id)
    matching = _find_matching_subject(body.subject, subjects)
    if not matching:
        raise HTTPException(status_code=404, detail="Materia nao encontrada")

    chat_id = str(uuid.uuid4())
    set_chat(user_id, chat_id, matching, [])
    return ChatResponse(chat_id=chat_id, subject=matching)


@router.post("/chat/{chat_id}/message", response_model=MessageResponse)
async def send_message(
    chat_id: str,
    body: MessageRequest,
    user_id: str = Depends(require_user_id),
):
    started_at = time.perf_counter()
    trace_id = str(uuid.uuid4())
    processing_times: dict[str, float] = {}
    stage_statuses: dict = {}
    classifier_metadata: dict = {}
    student: dict | None = None
    user_id = validate_path_component(user_id)

    can_use, msg = check_token_limit(user_id)
    if not can_use:
        raise HTTPException(status_code=429, detail=msg)

    chat = get_chat(user_id, chat_id)
    if not chat:
        raise HTTPException(status_code=404, detail="Chat nao encontrado")

    subject = chat["subject"]
    
    # Validar se o usuário ainda tem acesso a esta matéria
    allowed_subjects = list_subjects(user_id)
    def norm(name: str) -> str:
        return name.replace(" ", "_").lower()
    if norm(subject) not in [norm(s) for s in allowed_subjects]:
        raise HTTPException(
            status_code=403,
            detail="Acesso negado: você não tem acesso a esta matéria."
        )

    logger.info("Chat: processando mensagem para %s/%s", user_id, subject)

    user_msg = {"role": "user", "content": body.message}
    chat["messages"].append(user_msg)
    set_chat(user_id, chat_id, subject, chat["messages"])

    # Análise prévia: quick (saudação) vs rag (pergunta de conteúdo)
    analysis = await analyze_question(body.message, subject, chat["messages"])
    dok = analysis.dok
    theme = analysis.theme
    prompt_tipo = analysis.prompt_type
    query_expandida = analysis.expanded_query
    interaction_semantics = analysis.semantics
    processing_times.update(analysis.processing_times)
    stage_statuses = dict(analysis.stage_statuses)
    classifier_metadata = dict(analysis.classifier_metadata)

    if prompt_tipo == "quick":
        # Resposta rápida sem indexar/buscar
        hits = []
        answer_started_at = time.perf_counter()
        answer, log_msg, model_used = await answer_with_groq(
            body.message, hits, chat["messages"], quick_mode=True, subject=subject
        )
        processing_times["answer_generation"] = time.perf_counter() - answer_started_at
        logger.info("Chat: resposta quick para %s (modelo: %s)", subject, model_used)
    else:
        # RAG: indexar e buscar com query expandida
        loop = asyncio.get_event_loop()
        retrieval_started_at = time.perf_counter()
        try:
            store, meta = await loop.run_in_executor(None, lambda: ensure_store(user_id, subject))
            logger.info("Chat: indice pronto para %s - %d chunks", subject, meta.get("chunks", 0))

            hits = await loop.run_in_executor(None, lambda: search(user_id, subject, query_expandida))
        except Exception as exc:
            processing_times["retrieval"] = time.perf_counter() - retrieval_started_at
            _save_metrics(
                trace_id,
                user_id,
                student["profile_id"] if student is not None else None,
                chat_id,
                subject,
                started_at,
                processing_times,
                _estimate_pipeline_tokens(body.message, chat["messages"], [], ""),
                "error",
                None,
                None,
                stage_statuses,
                classifier_metadata,
                {
                    "interaction_status": "skipped",
                    "profile_status": "skipped",
                },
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
            body.message, hits, chat["messages"], subject=subject
        )
        processing_times["answer_generation"] = time.perf_counter() - answer_started_at

    try:
        student = _get_or_create_student(user_id, allowed_subjects)
    except Exception as exc:
        logger.warning("Falha ao criar estudante para o chat: %s", exc)
        student = None

    tokens = _estimate_pipeline_tokens(body.message, chat["messages"], hits, answer)

    if model_used == "GROQ_ERROR":
        _save_metrics(
            trace_id,
            user_id,
            student["profile_id"] if student is not None else None,
            chat_id,
            subject,
            started_at,
            processing_times,
            tokens,
            "groq_error",
            model_used,
            None,
            stage_statuses,
            classifier_metadata,
            {
                "interaction_status": "skipped",
                "profile_status": "skipped",
            },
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
            trace_id=trace_id,
        )

    if prompt_tipo != "quick" and interaction_semantics.learning_eligible:
        try:
            save_question(user_id, subject, body.message, chat_id, answer)
        except Exception as exc:
            logger.warning("Falha ao salvar pergunta: %s", exc)

    assistant_msg = {"role": "assistant", "content": answer}
    chat["messages"].append(assistant_msg)
    set_chat(user_id, chat_id, subject, chat["messages"])

    persistence_status = "success"
    interaction_id = None
    profile_status = "skipped"
    interaction_status = "skipped"
    try:
        if student is None:
            student = _get_or_create_student(user_id, allowed_subjects)
        record_result = record_learning_interaction(
            profile_id=student["profile_id"],
            user_id=user_id,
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
            answer_model=model_used,
            lumia_version=LUMIA_VERSION,
            trace_id=trace_id,
            interaction_type=interaction_semantics.kind,
            interaction_type_confidence=interaction_semantics.confidence,
            interaction_type_reason=interaction_semantics.reason,
            learning_eligible=interaction_semantics.learning_eligible,
        )
        interaction_id = record_result.interaction_id
        interaction_status = record_result.interaction_status
        profile_status = record_result.profile_status
        if interaction_status != "success" or profile_status == "error":
            persistence_status = "persistence_error"
    except Exception as exc:
        persistence_status = "persistence_error"
        logger.warning("Falha ao persistir aprendizagem do chat: %s", exc)
    finally:
        _save_metrics(
            trace_id,
            user_id,
            student["profile_id"] if student is not None else None,
            chat_id,
            subject,
            started_at,
            processing_times,
            tokens,
            persistence_status,
            model_used,
            interaction_id,
            stage_statuses,
            classifier_metadata,
            {
                "interaction_status": interaction_status,
                "profile_status": profile_status,
            },
        )

    logger.info("Chat: resposta enviada para %s (modelo: %s)", subject, model_used)
    increment_user_usage(user_id)

    hit_models = [Hit(text=h["text"], source=h["source"], score=h.get("score")) for h in hits]
    return MessageResponse(
        answer=answer,
        hits=hit_models,
        log=log_msg,
        model=model_used,
        dok_level=dok.level,
        dok_confidence=dok.confidence,
        theme=theme,
        trace_id=trace_id,
    )
