"""Learning interaction recording and profile rebuild orchestration."""
from dataclasses import dataclass

from app.services import learning_store


@dataclass(frozen=True)
class LearningRecordResult:
    interaction_id: str | None
    interaction_status: str
    profile_status: str


def record_learning_interaction(
    *,
    profile_id: str,
    user_id: str,
    chat_id: str,
    question: str,
    answer: str,
    dok_level: int,
    dok_confidence: float,
    dok_source: str | None,
    dok_methodology_version: str | None,
    dok_prompt_version: str | None,
    dok_classifier_model: str | None,
    dok_rationale: str | None,
    interaction_type: str,
    interaction_type_confidence: float,
    interaction_type_reason: str | None,
    learning_eligible: bool,
    theme: str | None,
    subject: str | None,
    answer_model: str | None,
    lumia_version: str | None,
    trace_id: str | None,
) -> LearningRecordResult:
    student = learning_store.get_student_by_profile_id(profile_id)
    if student is None:
        return LearningRecordResult(
            interaction_id=None,
            interaction_status="error",
            profile_status="error",
        )

    interaction = learning_store.save_student_interaction(
        student_id=student["student_id"],
        profile_id=profile_id,
        chat_id=chat_id,
        question=question,
        answer=answer,
        dok_level=dok_level,
        dok_confidence=dok_confidence,
        dok_source=dok_source,
        dok_methodology_version=dok_methodology_version,
        dok_prompt_version=dok_prompt_version,
        dok_classifier_model=dok_classifier_model,
        dok_rationale=dok_rationale,
        interaction_type=interaction_type,
        interaction_type_confidence=interaction_type_confidence,
        interaction_type_reason=interaction_type_reason,
        learning_eligible=learning_eligible,
        theme=theme,
        subject=subject,
        model=answer_model,
        lumia_version=lumia_version,
        trace_id=trace_id,
    )

    if not learning_eligible:
        return LearningRecordResult(
            interaction_id=interaction["interaction_id"],
            interaction_status="success",
            profile_status="skipped",
        )

    try:
        profile = learning_store.rebuild_learning_profile_by_profile_id(
            profile_id,
            model=answer_model,
            lumia_version=lumia_version,
        )
    except Exception:
        profile = None
    return LearningRecordResult(
        interaction_id=interaction["interaction_id"],
        interaction_status="success",
        profile_status="rebuilt" if profile is not None else "error",
    )
