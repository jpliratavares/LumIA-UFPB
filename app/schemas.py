"""Schemas Pydantic centralizados."""
from pydantic import BaseModel, Field
from typing import List


class CreateChatRequest(BaseModel):
    subject: str


class MessageRequest(BaseModel):
    message: str


class ChatResponse(BaseModel):
    chat_id: str
    subject: str


class Hit(BaseModel):
    text: str
    source: str
    score: float | None = None


class MessageResponse(BaseModel):
    answer: str
    hits: List[Hit]
    log: str | None = None
    model: str = "FAISS"


class UploadRequest(BaseModel):
    subject: str
    filename: str
    content: str


class SigaaLoginRequest(BaseModel):
    user_id: str
    username: str
    password: str
    url: str | None = None
    institution: str | None = None


class UrlUploadRequest(BaseModel):
    url: str
    course_id: str
    course_name: str
    filename: str | None = None


class SetTokenLimitRequest(BaseModel):
    daily_limit: int = Field(gt=0)


class UserTokenStats(BaseModel):
    user_id: str
    daily_limit: int
    usage_today: int
    last_reset_date: str | None


class LoginResponse(BaseModel):
    status: str = "ok"
    token: str
    user_id: str
    user_name: str
    subjects: List[str]
