"""Schemas Pydantic centralizados."""
from pydantic import BaseModel, Field
from typing import List, Dict, Literal


class SubjectInfo(BaseModel):
    id: str
    name: str
    raw: str | None = None


class SubjectsResponse(BaseModel):
    subjects: List[SubjectInfo]


class UserMeResponse(BaseModel):
    user_id: str
    role: Literal["student", "teacher"]
    is_platform_admin: bool
    can_upload_content: bool
    can_view_analytics: bool
    can_manage_platform: bool
    can_use_test_mode: bool = False
    test_mode_enabled: bool = False
    test_mode_subject_id: str | None = None
    test_mode_subject_name: str | None = None


class TestModeUpdateRequest(BaseModel):
    enabled: bool
    subject_id: str | None = None


class CreateChatRequest(BaseModel):
    subject: str


class MessageRequest(BaseModel):
    message: str


class ChatResponse(BaseModel):
    chat_id: str
    subject: str


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str


class ChatSummary(BaseModel):
    chat_id: str
    subject: str
    title: str
    message_count: int
    updated_at: str | None = None


class ChatListResponse(BaseModel):
    chats: List[ChatSummary]


class ChatDetailResponse(BaseModel):
    chat_id: str
    subject: str
    title: str
    messages: List[ChatMessage]
    updated_at: str | None = None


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
    portal_type: Literal["student", "teacher"] = "student"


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
    role: Literal["student", "teacher"] = "student"
    portal_type: Literal["student", "teacher"] = "student"
    subjects: List[SubjectInfo]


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
