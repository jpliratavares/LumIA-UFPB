"""Chat message pipeline orchestration."""
import asyncio
from dataclasses import dataclass
import logging
import time
import uuid

from fastapi import HTTPException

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
from app.services.rag_service import (
    ensure_store,
    search,
    get_chat,
    set_chat,
    list_subjects,
)
from app.services.token_service import (
    check_token_limit,
    increment_user_usage,
)

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ChatPipelineCommand:
    user_id: str
    chat_id: str
    message: str
    guided_question: bool = False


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


def _rag_observability(hits: list[dict]) -> dict:
    scored_hits = [
        hit for hit in hits
        if isinstance(hit, dict)
    ]
    scores = [
        float(hit["score"])
        for hit in scored_hits
        if isinstance(hit.get("score"), (int, float))
    ]
    return {
        "retrieved_document_count": len(scored_hits),
        "sources": list(dict.fromkeys(
            str(hit.get("source"))
            for hit in scored_hits
            if hit.get("source")
        )),
        "top_score": max(scores) if scores else None,
        "hits": [
            {
                "source": hit.get("source"),
                "score": hit.get("score"),
                "text": str(hit.get("text", ""))[:500],
            }
            for hit in scored_hits
        ],
    }


async def process_chat_message(command: ChatPipelineCommand) -> dict:
    started_at = time.perf_counter()
    trace_id = str(uuid.uuid4())
    processing_times: dict[str, float] = {}
    stage_statuses: dict = {}
    classifier_metadata: dict = {}
    student: dict | None = None

    can_use, msg = check_token_limit(command.user_id)
    if not can_use:
        raise HTTPException(status_code=429, detail=msg)

    chat = get_chat(command.user_id, command.chat_id)
    if not chat:
        raise HTTPException(status_code=404, detail="Chat nao encontrado")

    subject = chat["subject"]

    allowed_subjects = list_subjects(command.user_id)

    def norm(name: str) -> str:
        return name.replace(" ", "_").lower()

    if norm(subject) not in [norm(s) for s in allowed_subjects]:
        raise HTTPException(
            status_code=403,
            detail="Acesso negado: você não tem acesso a esta matéria."
        )

    logger.info("Chat: processando mensagem para %s/%s", command.user_id, subject)

    user_msg = {"role": "user", "content": command.message}
    chat["messages"].append(user_msg)
    set_chat(command.user_id, command.chat_id, subject, chat["messages"])

    analysis = await analyze_question(command.message, subject, chat["messages"])
    dok = analysis.dok
    theme = analysis.theme
    prompt_tipo = analysis.prompt_type
    query_expandida = analysis.expanded_query
    interaction_semantics = analysis.semantics
    processing_times.update(analysis.processing_times)
    stage_statuses = dict(analysis.stage_statuses)
    classifier_metadata = dict(analysis.classifier_metadata)
    classifier_metadata["question_origin"] = "curated_selection" if command.guided_question else "student_authored"

    try:
        student = _get_or_create_student(command.user_id, allowed_subjects)
    except Exception as exc:
        logger.warning("Falha ao criar estudante para o chat: %s", exc)
        student = None

    if prompt_tipo == "quick":
        hits = []
        answer_started_at = time.perf_counter()
        answer, log_msg, model_used = await answer_with_groq(
            command.message, hits, chat["messages"], quick_mode=True, subject=subject
        )
        processing_times["answer_generation"] = time.perf_counter() - answer_started_at
        logger.info("Chat: resposta quick para %s (modelo: %s)", subject, model_used)
    else:
        loop = asyncio.get_event_loop()
        retrieval_started_at = time.perf_counter()
        try:
            store, meta = await loop.run_in_executor(None, lambda: ensure_store(command.user_id, subject))
            logger.info("Chat: indice pronto para %s - %d chunks", subject, meta.get("chunks", 0))

            hits = await loop.run_in_executor(None, lambda: search(command.user_id, subject, query_expandida))
        except Exception as exc:
            processing_times["retrieval"] = time.perf_counter() - retrieval_started_at
            _save_metrics(
                trace_id,
                command.user_id,
                student["profile_id"] if student is not None else None,
                command.chat_id,
                subject,
                started_at,
                processing_times,
                _estimate_pipeline_tokens(command.message, chat["messages"], [], ""),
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
            command.message, hits, chat["messages"], subject=subject
        )
        processing_times["answer_generation"] = time.perf_counter() - answer_started_at

    tokens = _estimate_pipeline_tokens(command.message, chat["messages"], hits, answer)
    rag_metadata = _rag_observability(hits)

    if model_used == "GROQ_ERROR":
        _save_metrics(
            trace_id,
            command.user_id,
            student["profile_id"] if student is not None else None,
            command.chat_id,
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
                "rag": rag_metadata,
            },
        )
        logger.warning("Chat: erro Groq para %s; retornando sem fallback", subject)
        return {
            "answer": answer,
            "hits": [],
            "log": log_msg,
            "model": model_used,
            "dok_level": dok.level,
            "dok_confidence": dok.confidence,
            "theme": theme,
            "trace_id": trace_id,
        }

    if not command.guided_question and prompt_tipo != "quick" and interaction_semantics.learning_eligible:
        try:
            save_question(command.user_id, subject, command.message, command.chat_id, answer)
        except Exception as exc:
            logger.warning("Falha ao salvar pergunta: %s", exc)

    assistant_msg = {"role": "assistant", "content": answer}
    chat["messages"].append(assistant_msg)
    set_chat(command.user_id, command.chat_id, subject, chat["messages"])

    persistence_status = "success"
    interaction_id = None
    profile_status = "skipped"
    interaction_status = "skipped"
    try:
        if not command.guided_question:
            if student is None:
                student = _get_or_create_student(command.user_id, allowed_subjects)
            record_result = record_learning_interaction(
                profile_id=student["profile_id"],
                user_id=command.user_id,
                chat_id=command.chat_id,
                question=command.message,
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
            command.user_id,
            student["profile_id"] if student is not None else None,
            command.chat_id,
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
                "rag": rag_metadata,
            },
        )

    logger.info("Chat: resposta enviada para %s (modelo: %s)", subject, model_used)
    increment_user_usage(command.user_id)

    return {
        "answer": answer,
        "hits": hits,
        "log": log_msg,
        "model": model_used,
        "dok_level": dok.level,
        "dok_confidence": dok.confidence,
        "theme": theme,
        "trace_id": trace_id,
    }
