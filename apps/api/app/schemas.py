"""Schemas Pydantic centralizados."""
from pydantic import BaseModel, Field, field_validator
from typing import List, Dict, Literal


class CreateChatRequest(BaseModel):
    subject: str


class MessageRequest(BaseModel):
    message: str


class ChatResponse(BaseModel):
    chat_id: str
    subject: str


class ChatMessage(BaseModel):
    role: str
    content: str


class ChatSummary(BaseModel):
    chat_id: str
    subject: str
    message_count: int
    preview: str = ""
    updated_at: float = 0


class ChatDetail(BaseModel):
    chat_id: str
    subject: str
    messages: List[ChatMessage]


class Hit(BaseModel):
    text: str
    source: str
    score: float | None = None


class MessageResponse(BaseModel):
    answer: str
    hits: List[Hit]
    log: str | None = None
    model: str = "FAISS"
    dok_level: int | None = None
    dok_confidence: float | None = None
    theme: str | None = None
    trace_id: str | None = None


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


    @field_validator("url")
    @classmethod
    def validate_sigaa_origin(cls, value):
        from app.config import APP_ENV
        if APP_ENV in ("prod", "production") and value not in (
            None, "", "https://sigaa.ufpb.br", "https://sigaa.ufpb.br/"
        ):
            raise ValueError("Origem SIGAA inválida")
        return value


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
    profile_id: str | None = None
    user_name: str
    role: Literal["student", "teacher", "developer"] = "student"
    subjects: List[str]


class TopQuestionAnalytics(BaseModel):
    question: str
    topic: str
    count: int
    category: str


class PeriodAnalyticsPoint(BaseModel):
    date: str
    count: int
    most_frequent_question: str = ""
    most_frequent_count: int = 0


class WeeklyAnalyticsPoint(BaseModel):
    week_start: str
    week_end: str
    label: str
    count: int
    most_frequent_question: str = ""
    most_frequent_count: int = 0


class DetailedQuestionSample(BaseModel):
    question: str
    topic: str
    count: int
    category: str
    similar_questions: List[str] = []


class SubjectAnalyticsResponse(BaseModel):
    subject: str
    total_questions: int
    unique_users: int
    top_questions: List[TopQuestionAnalytics]
    by_category: Dict[str, int]
    by_period: List[PeriodAnalyticsPoint]
    by_week: List[WeeklyAnalyticsPoint]
    questions_sample: List[DetailedQuestionSample]
    period_days: int


class AnalyticsResponse(BaseModel):
    subjects: List[SubjectAnalyticsResponse]


class InnovationSuggestion(BaseModel):
    id: str
    kind: Literal["duvida", "abordagem"]
    title: str
    prompt: str
    reason: str
    priority: Literal["alta", "media", "baixa"]
    related_topic: str
    category: str
    resources: List[Dict[str, str]] = []
    teacher_decision: Literal["pendente", "aceitar", "recusar"] = "pendente"


class InnovationSubjectResponse(BaseModel):
    subject: str
    period_days: int
    suggestions: List[InnovationSuggestion]


class InnovationAnalyticsResponse(BaseModel):
    subjects: List[InnovationSubjectResponse]


class InnovationDecisionRequest(BaseModel):
    suggestion_id: str
    subject: str
    decision: Literal["aceitar", "recusar"]
