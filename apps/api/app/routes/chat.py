"""Rotas de chat."""
import asyncio
import logging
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
from app.services.llm_service import answer_with_groq, classify_prompt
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
    prompt_tipo, query_expandida = await classify_prompt(body.message, subject=subject)

    if prompt_tipo == "quick":
        # Resposta rápida sem indexar/buscar
        hits = []
        answer, log_msg, model_used = await answer_with_groq(
            body.message, hits, chat["messages"], quick_mode=True, subject=subject
        )
        logger.info("Chat: resposta quick para %s (modelo: %s)", subject, model_used)
    else:
        # RAG: indexar e buscar com query expandida
        loop = asyncio.get_event_loop()
        store, meta = await loop.run_in_executor(None, lambda: ensure_store(user_id, subject))
        logger.info("Chat: índice pronto para %s - %d chunks", subject, meta.get("chunks", 0))

        hits = await loop.run_in_executor(None, lambda: search(user_id, subject, query_expandida))
        logger.info("Chat: busca retornou %d hits para %s (query: %s)", len(hits), subject, query_expandida[:50])
        answer, log_msg, model_used = await answer_with_groq(
            body.message, hits, chat["messages"], subject=subject
        )

    if model_used == "GROQ_ERROR":
        logger.warning("Chat: erro Groq para %s; retornando sem fallback", subject)
        return MessageResponse(
            answer=answer,
            hits=[],
            log=log_msg,
            model=model_used,
        )

    if prompt_tipo != "quick":
        try:
            save_question(user_id, subject, body.message, chat_id, answer)
        except Exception as exc:
            logger.warning("Falha ao salvar pergunta: %s", exc)

    assistant_msg = {"role": "assistant", "content": answer}
    chat["messages"].append(assistant_msg)
    set_chat(user_id, chat_id, subject, chat["messages"])

    logger.info("Chat: resposta enviada para %s (modelo: %s)", subject, model_used)
    increment_user_usage(user_id)

    hit_models = [Hit(text=h["text"], source=h["source"], score=h.get("score")) for h in hits]
    return MessageResponse(
        answer=answer,
        hits=hit_models,
        log=log_msg,
        model=model_used,
    )
