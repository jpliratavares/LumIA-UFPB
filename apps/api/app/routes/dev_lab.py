"""All experimental routes have a separate developer-only dependency."""
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.services import dev_lab_service as service
from app.services.dev_lab_auth import require_developer

router = APIRouter(prefix="/api/dev-lab", tags=["dev-lab"],
                   dependencies=[Depends(require_developer)], include_in_schema=False)

class Start(BaseModel):
    subject: str = Field(min_length=1, max_length=250)
    objective: str = Field(default="", max_length=1000)
    mode: Literal["demo", "live"]
    language: service.LabLanguage = "pt-BR"

class Selection(BaseModel):
    question_id: str = Field(min_length=1, max_length=100)
    language: service.LabLanguage | None = None

class Message(BaseModel):
    text: str = Field(min_length=1, max_length=3000)
    language: service.LabLanguage | None = None

class Feedback(BaseModel):
    value: Literal["resolved", "partial", "unresolved", "skipped"]

@router.get("/capabilities")
def capabilities():
    return service.capabilities()

@router.get("/sessions")
def sessions(uid: str = Depends(require_developer)):
    return service.list_sessions(uid)

@router.post("/sessions")
async def create(body: Start, uid: str = Depends(require_developer)):
    return await service.create(uid, body.subject, body.objective.strip(), body.mode, language=body.language)

@router.get("/sessions/{key}")
def get(key: str, uid: str = Depends(require_developer)):
    return service.get(uid, key)

@router.post("/sessions/{key}/select")
async def select(key: str, body: Selection, uid: str = Depends(require_developer)):
    return await service.select(uid, key, body.question_id, language=body.language)

@router.post("/sessions/{key}/free")
def free(key: str, uid: str = Depends(require_developer)):
    return service.free(uid, key)

@router.post("/sessions/{key}/message")
async def message(key: str, body: Message, uid: str = Depends(require_developer)):
    if not body.text.strip():
        raise HTTPException(422, "Informe uma mensagem.")
    return await service.message(uid, key, body.text.strip(), language=body.language)

@router.post("/sessions/{key}/resolution")
def resolution(key: str, body: Feedback, uid: str = Depends(require_developer)):
    return service.resolution(uid, key, body.value)
