"""Rotas de chat."""
import asyncio
import logging
import uuid

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException

from app.schemas import (
    CreateChatRequest,
    MessageRequest,
    ChatResponse,
    ChatListResponse,
    ChatDetailResponse,
    ChatSummary,
    MessageResponse,
    Hit,
    SubjectInfo,
    SubjectsResponse,
    UserMeResponse,
    TestModeUpdateRequest,
)
from app.services.subject_service import find_matching_subject, list_subject_records, build_subject_record
from app.services.professor_service import is_professor_of
from app.services.rbac_service import is_master_admin, is_content_uploader
from app.services.test_mode_service import (
    apply_test_mode_filter,
    can_use_test_mode,
    get_test_mode,
    list_all_system_subject_records,
    set_test_mode,
)
from app.services.subject_service import get_user_role
from app.security import require_user_id, validate_path_component
from app.services.llm_service import answer_with_groq, classify_prompt
from app.services.questions_service import save_question
from app.services.materials_service import list_subject_files as get_subject_files
from app.services.rag_service import (
    ensure_store,
    search,
    get_chat,
    set_chat,
    get_all_subjects_in_system,
    list_subjects,
    list_user_chats,
    invalidate_user,
    _chat_title,
    _chat_updated_at,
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
    return find_matching_subject(requested, available)


@router.get("/api/user/me", response_model=UserMeResponse)
def get_current_user(user_id: str = Depends(require_user_id)):
    user_id = validate_path_component(user_id)
    master = is_master_admin(user_id)
    role = get_user_role(user_id)
    professor = is_professor_of(user_id)
    uploader = is_content_uploader(user_id)
    can_manage = master
    # Permissões operacionais (upload/analytics) ≠ cargo exibido (role do SIGAA).
    can_upload = master or uploader or professor
    can_analytics = master or professor
    test_mode = get_test_mode(user_id)
    return UserMeResponse(
        user_id=user_id,
        role=role,
        is_platform_admin=master,
        can_upload_content=can_upload,
        can_view_analytics=can_analytics,
        can_manage_platform=can_manage,
        can_use_test_mode=can_use_test_mode(user_id),
        test_mode_enabled=bool(test_mode.get("enabled")),
        test_mode_subject_id=test_mode.get("subject_id"),
        test_mode_subject_name=test_mode.get("subject_name"),
    )


def _load_subject_records(user_id: str) -> list[dict]:
    if is_master_admin(user_id):
        return list_all_system_subject_records(get_all_subjects_in_system())
    return list_subject_records(user_id)


@router.put("/api/user/test-mode")
def update_test_mode(
    body: TestModeUpdateRequest,
    user_id: str = Depends(require_user_id),
):
    user_id = validate_path_component(user_id)
    if not can_use_test_mode(user_id):
        raise HTTPException(status_code=403, detail="Modo de teste não disponível.")

    subject_id = None
    subject_name = None
    if body.enabled:
        if not body.subject_id:
            raise HTTPException(
                status_code=400,
                detail="Selecione uma matéria para ativar o modo de teste.",
            )
        subject_id = validate_path_component(body.subject_id)
        all_records = _load_subject_records(user_id)
        matched = find_matching_subject(subject_id, [r["id"] for r in all_records])
        if not matched:
            raise HTTPException(status_code=404, detail="Matéria não encontrada.")
        selected = next(r for r in all_records if r["id"] == matched)
        subject_id = selected["id"]
        subject_name = selected["name"]

    state = set_test_mode(user_id, body.enabled, subject_id, subject_name)
    return {
        "status": "ok",
        "test_mode": state,
    }


@router.get("/subjects", response_model=SubjectsResponse)
def get_subjects(
    all_subjects: bool = False,
    user_id: str = Depends(require_user_id),
):
    user_id = validate_path_component(user_id)
    if all_subjects and not can_use_test_mode(user_id):
        raise HTTPException(
            status_code=403,
            detail="Listagem completa de matérias não disponível para este usuário.",
        )
    records = _load_subject_records(user_id)
    if not all_subjects:
        records = apply_test_mode_filter(user_id, records)
    return SubjectsResponse(subjects=[SubjectInfo(**record) for record in records])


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


@router.get("/subjects/{subject}/files")
def get_subject_materials(subject: str, user_id: str = Depends(require_user_id)):
    """Lista materiais upados (shared + usuário) para uma matéria. Acesso restrito a usuários autorizados."""
    user_id = validate_path_component(user_id)
    subject = validate_path_component(subject)
    
    # Validar se o usuário tem acesso a esta matéria
    allowed_subjects = list_subjects(user_id)
    matching = _find_matching_subject(subject, allowed_subjects)
    if not matching:
        raise HTTPException(
            status_code=403,
            detail="Acesso negado: você não tem acesso a esta matéria.",
        )

    files = get_subject_files(user_id, matching)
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


@router.get("/chat", response_model=ChatListResponse)
def list_chats(
    subject: str | None = None,
    user_id: str = Depends(require_user_id),
):
    user_id = validate_path_component(user_id)
    if subject:
        subject = validate_path_component(subject)
        allowed = list_subjects(user_id)
        matching = _find_matching_subject(subject, allowed)
        if not matching:
            raise HTTPException(status_code=404, detail="Materia nao encontrada")
        subject = matching

    chats = list_user_chats(user_id, subject)
    return ChatListResponse(chats=[ChatSummary(**item) for item in chats])


@router.get("/chat/{chat_id}", response_model=ChatDetailResponse)
def get_chat_detail(chat_id: str, user_id: str = Depends(require_user_id)):
    user_id = validate_path_component(user_id)
    chat = get_chat(user_id, chat_id)
    if not chat:
        raise HTTPException(status_code=404, detail="Chat nao encontrado")

    subject = chat["subject"]
    allowed_subjects = list_subjects(user_id)
    if not _find_matching_subject(subject, allowed_subjects):
        raise HTTPException(
            status_code=403,
            detail="Acesso negado: você não tem acesso a esta matéria.",
        )

    return ChatDetailResponse(
        chat_id=chat_id,
        subject=subject,
        title=_chat_title(chat),
        messages=chat.get("messages", []),
        updated_at=_chat_updated_at(chat_id, chat, user_id),
    )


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
    if not _find_matching_subject(subject, allowed_subjects):
        raise HTTPException(
            status_code=403,
            detail="Acesso negado: você não tem acesso a esta matéria.",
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
