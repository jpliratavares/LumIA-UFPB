"""Pedagogical Analytics V1 routes."""
import json

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response

from app.security import require_professor_or_admin, validate_path_component
from app.services.learning_analytics_service import LearningAnalyticsService
from app.services.guided_service import aggregate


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


def _collective_report(report: dict) -> dict:
    # Individual evidence stays in the internal research store. No raw evidence on teacher routes.
    evidence = report.pop("question_evidence", [])
    report.pop("student_dok_history", None)
    analyzed = [row for row in evidence if row.get("evidence_sufficiency")]
    report["evidence_summary"] = {
        "entries": len(evidence), "analyzed": len(analyzed),
        "insufficient": sum(row.get("evidence_sufficiency") == "insufficient" for row in analyzed),
        "unclassified": len(evidence) - len(analyzed),
    }
    report["engagement"] = aggregate(report["subject"].get("subject_ref", report["subject"]["subject_key"]), report["period_days"])
    return report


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


@router.api_route("/subjects/{subject_ref}/students{private_path:path}", methods=["GET", "POST"])
def student_level_analytics_removed(subject_ref: str, private_path: str = ""):
    raise HTTPException(status_code=404, detail="Analytics por estudante nao disponivel.")


@router.get("/subjects/{subject_ref}/export")
def export_subject_analytics(
    subject_ref: str,
    period: str | None = None,
    user_id: str = Depends(require_professor_or_admin),
):
    try:
        report = _service().build_subject_analytics(
            user_id,
            validate_path_component(subject_ref),
            period_days=_period_days(period),
        )
        filename = f"analytics-{subject_ref}-{report['period_days']}d.json"
        return Response(
            content=json.dumps(_collective_report(report), ensure_ascii=False, indent=2),
            media_type="application/json",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )
    except Exception as exc:
        raise _translate_error(exc)


@router.get("/subjects/{subject_ref}")
def get_subject_analytics(
    subject_ref: str,
    period: str | None = None,
    user_id: str = Depends(require_professor_or_admin),
):
    try:
        return _collective_report(_service().build_subject_analytics(
            user_id,
            validate_path_component(subject_ref),
            period_days=_period_days(period),
        ))
    except Exception as exc:
        raise _translate_error(exc)
