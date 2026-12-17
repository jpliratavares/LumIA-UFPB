"""Rotas de chat."""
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
from app.security import require_user_id, validate_path_component, validate_subject_component
from app.services.chat_pipeline import ChatPipelineCommand, process_chat_message
from app.services.materials_service import list_subject_files as get_subject_files
from app.services.rag_service import (
    ensure_store,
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
    subject = validate_subject_component(subject) if subject else None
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
    subject = validate_subject_component(subject)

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
    chat_id = validate_path_component(chat_id)
    result = await process_chat_message(
        ChatPipelineCommand(
            user_id=user_id,
            chat_id=chat_id,
            message=body.message,
        )
    )
    hit_models = [
        Hit(text=h["text"], source=h["source"], score=h.get("score"))
        for h in result["hits"]
    ]
    return MessageResponse(**{**result, "hits": hit_models})
