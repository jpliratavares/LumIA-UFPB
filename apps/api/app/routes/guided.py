"""Guided entry: authoring, RAG answer, optional ungraded follow-up, participation."""
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.security import require_verified_user, require_professor_or_admin, validate_path_component, validate_subject_component
from app.services import guided_service as service, rag_service
from app.services.learning_analytics_service import LearningAnalyticsService
from app.services.subject_resolver import resolve_subject
from app.services.chat_pipeline import ChatPipelineCommand, process_chat_message

router = APIRouter(prefix="/guided", tags=["guided"])

class AuthorQuestion(BaseModel):
    question: str = Field(min_length=1, max_length=1000)
    material: str = Field(min_length=1, max_length=500)
    follow_up: str = Field(default="", max_length=1000)

class Selection(BaseModel):
    question_id: str

class Event(BaseModel):
    event: Literal["fallback", "resolved", "unresolved", "assessment_skipped", "assessment_completed"]
    response: str | None = Field(default=None, max_length=6000)


def _teacher_ref(uid, ref):
    validate_path_component(ref)
    # Require exact reference; never resolve a generic name to another section.
    if not any(s.get("subject_ref", s["subject_key"]) == ref
               for s in LearningAnalyticsService().get_authorized_subjects(uid)):
        raise HTTPException(403, "Disciplina não autorizada.")
    return ref


@router.get("/catalog/{ref}")
def catalog(ref: str, uid: str = Depends(require_professor_or_admin)):
    return {"questions": service.questions(_teacher_ref(uid, ref))}


@router.post("/catalog/{ref}")
def author(ref: str, body: AuthorQuestion, uid: str = Depends(require_professor_or_admin)):
    _teacher_ref(uid, ref)
    if not body.question.strip() or not body.material.strip():
        raise HTTPException(422, "Informe pergunta e referência do material.")
    return {"id": service.add_question(ref, body.question.strip(), body.material.strip(), body.follow_up.strip())}


@router.delete("/catalog/{ref}/{question_id}")
def retire(ref: str, question_id: str, uid: str = Depends(require_professor_or_admin)):
    service.retire_question(_teacher_ref(uid, ref), question_id)
    return {"status": "ok"}


@router.post("/offer/{subject}")
def offer(subject: str, uid: str = Depends(require_verified_user)):
    validate_subject_component(subject)
    if subject not in rag_service.list_subjects(uid):
        raise HTTPException(403, "Disciplina não autorizada.")
    return service.start(uid, resolve_subject(subject).subject_ref, subject)


@router.post("/attempt/{key}/select")
async def select(key: str, body: Selection, uid: str = Depends(require_verified_user)):
    attempt, question, chat_id = service.claim(uid, key, body.question_id)
    try:
        if attempt["raw_subject"] not in rag_service.list_subjects(uid):
            raise HTTPException(403, "Disciplina não autorizada.")
        rag_service.set_chat(uid, chat_id, attempt["raw_subject"], [])
        result = await process_chat_message(ChatPipelineCommand(uid, chat_id, question["question"], guided_question=True))
        if result.get("model") == "GROQ_ERROR":
            raise HTTPException(502, "Não foi possível gerar a resposta. Tente novamente.")
    except BaseException:
        service.finish(uid, key, False)
        raise
    service.finish(uid, key, True, question["follow_up"])
    return {"chat_id": chat_id, "question": question["question"], "answer": result["answer"], "follow_up": question["follow_up"]}


@router.post("/attempt/{key}/event")
def event(key: str, body: Event, uid: str = Depends(require_verified_user)):
    service.record(uid, key, body.event, body.response)
    return {"status": "ok"}


@router.get("/chat/{chat_id}")
def resume(chat_id: str, uid: str = Depends(require_verified_user)):
    return {"guidance": service.resume(uid, validate_path_component(chat_id))}
