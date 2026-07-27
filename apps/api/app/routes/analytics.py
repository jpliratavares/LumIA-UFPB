"""Pedagogical Analytics V1 routes."""
from fastapi import APIRouter, Depends, HTTPException

from app.security import require_professor_or_admin, validate_path_component
from app.services.learning_analytics_service import LearningAnalyticsService


router = APIRouter(prefix="/analytics", tags=["analytics"])


def _period_days(period: str | None) -> int:
    return {"7": 7, "30": 30, "90": 90}.get(period or "30", 30)


def _service() -> LearningAnalyticsService:
    return LearningAnalyticsService()


def _translate_error(exc: Exception) -> HTTPException:
    if isinstance(exc, HTTPException):
        return exc
    if isinstance(exc, PermissionError):
        return HTTPException(status_code=403, detail=str(exc))
    if isinstance(exc, LookupError):
        return HTTPException(status_code=404, detail=str(exc))
    return HTTPException(status_code=500, detail="Erro ao gerar analytics pedagogico")


@router.get("/dashboard")
def get_dashboard(
    period: str | None = None,
    user_id: str = Depends(require_professor_or_admin),
):
    try:
        return _service().build_dashboard(user_id, period_days=_period_days(period))
    except Exception as exc:
        raise _translate_error(exc)


@router.get("/subjects")
def get_subjects(user_id: str = Depends(require_professor_or_admin)):
    return {"subjects": _service().get_authorized_subjects(user_id)}


@router.get("/subjects/{subject_ref}")
def get_subject_analytics(
    subject_ref: str,
    period: str | None = None,
    user_id: str = Depends(require_professor_or_admin),
):
    try:
        return _service().build_subject_analytics(
            user_id,
            validate_path_component(subject_ref),
            period_days=_period_days(period),
        )
    except Exception as exc:
        raise _translate_error(exc)


@router.get("/subjects/{subject_ref}/students")
def get_subject_students(
    subject_ref: str,
    period: str | None = None,
    user_id: str = Depends(require_professor_or_admin),
):
    try:
        return {
            "students": _service().list_subject_students(
                user_id,
                validate_path_component(subject_ref),
                period_days=_period_days(period),
            )
        }
    except Exception as exc:
        raise _translate_error(exc)


@router.get("/subjects/{subject_ref}/students/{profile_id}/report")
def get_student_report(
    subject_ref: str,
    profile_id: str,
    period: str | None = None,
    user_id: str = Depends(require_professor_or_admin),
):
    try:
        return _service().build_student_report(
            user_id,
            validate_path_component(subject_ref),
            validate_path_component(profile_id),
            period_days=_period_days(period),
        )
    except Exception as exc:
        raise _translate_error(exc)


@router.post("/subjects/{subject_ref}/students/{profile_id}/report/rebuild")
def rebuild_student_report(
    subject_ref: str,
    profile_id: str,
    period: str | None = None,
    user_id: str = Depends(require_professor_or_admin),
):
    try:
        return _service().build_student_report(
            user_id,
            validate_path_component(subject_ref),
            validate_path_component(profile_id),
            period_days=_period_days(period),
            force_rebuild=True,
        )
    except Exception as exc:
        raise _translate_error(exc)
