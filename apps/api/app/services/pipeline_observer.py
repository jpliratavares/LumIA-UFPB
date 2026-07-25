"""Pipeline observability persistence."""
from app.services import learning_store


def save_pipeline_observation(
    *,
    trace_id: str,
    profile_id: str | None,
    interaction_id: str | None,
    user_id: str,
    chat_id: str | None,
    subject: str | None,
    pipeline_times: dict,
    tokens: dict,
    processing_times: dict,
    request_status: str,
    stage_statuses: dict,
    classifier_metadata: dict,
    analysis_metadata: dict,
    model: str | None,
    lumia_version: str | None,
) -> dict:
    return learning_store.save_pipeline_metrics(
        trace_id=trace_id,
        student_id=user_id,
        profile_id=profile_id,
        chat_id=chat_id,
        subject=subject,
        pipeline_times=pipeline_times,
        tokens=tokens,
        processing_times=processing_times,
        stage_statuses=stage_statuses,
        classifier_metadata=classifier_metadata,
        analysis_metadata=analysis_metadata,
        status=request_status,
        model=model,
        lumia_version=lumia_version,
        interaction_id=interaction_id,
    )
