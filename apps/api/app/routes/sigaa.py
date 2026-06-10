"""Rotas de sincronização SIGAA."""
import logging

from fastapi import APIRouter, Depends, HTTPException

from app.schemas import SigaaLoginRequest
from app.security import require_user_id, validate_path_component
from app.services.subject_service import find_matching_subject
from app.services.rag_service import invalidate_user, list_subjects

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/sigaa", tags=["sigaa"])

# Import do serviço legado (mantido na raiz)
try:
    from sigaa_sync_service import sync_service
except ImportError:
    sync_service = None


@router.post("/sync/start")
def start_sigaa_sync(body: SigaaLoginRequest, user_id: str = Depends(require_user_id)):
    user_id = validate_path_component(user_id)
    if not sync_service:
        raise HTTPException(status_code=500, detail="Serviço SIGAA não disponível")
    result = sync_service.start_sync(
        user_id,
        body.username,
        body.password,
        body.url or "https://sigaa.ufpb.br",
        body.institution or "UFPB",
        mode="sync",
    )
    return {"status": result}


@router.get("/sync/status")
def get_sigaa_sync_status(user_id: str = Depends(require_user_id)):
    user_id = validate_path_component(user_id)
    if not sync_service:
        raise HTTPException(status_code=500, detail="Serviço SIGAA não disponível")
    status = sync_service.get_status(user_id)
    return status


@router.get("/sync/logs")
def get_sigaa_sync_logs(user_id: str = Depends(require_user_id)):
    user_id = validate_path_component(user_id)
    if not sync_service:
        raise HTTPException(status_code=500, detail="Serviço SIGAA não disponível")
    status = sync_service.get_status(user_id)
    return {
        "logs": status.logs,
        "elapsed_time": status.elapsed_time,
        "status": status.status,
    }


@router.get("/courses")
def get_sigaa_courses(user_id: str = Depends(require_user_id)):
    user_id = validate_path_component(user_id)
    if not sync_service:
        raise HTTPException(status_code=500, detail="Serviço SIGAA não disponível")
    allowed = list_subjects(user_id)
    courses = sync_service.get_all_course_files(user_id)
    filtered = [
        course
        for course in courses
        if find_matching_subject(course.course_id, allowed)
        or find_matching_subject(course.course_name, allowed)
    ]
    return {"courses": filtered}


@router.get("/courses/{course_id}/files")
def get_course_files(course_id: str, user_id: str = Depends(require_user_id)):
    user_id = validate_path_component(user_id)
    if not sync_service:
        raise HTTPException(status_code=500, detail="Serviço SIGAA não disponível")
    course_files = sync_service.get_course_files(user_id, course_id)
    if not course_files:
        raise HTTPException(status_code=404, detail="Curso não encontrado")
    return course_files


@router.post("/download/{course_id}/{file_index}")
def download_sigaa_file(course_id: str, file_index: int, user_id: str = Depends(require_user_id)):
    user_id = validate_path_component(user_id)
    if not sync_service:
        raise HTTPException(status_code=500, detail="Serviço SIGAA não disponível")
    course_files = sync_service.get_course_files(user_id, course_id)
    if not course_files or file_index >= len(course_files.files):
        raise HTTPException(status_code=404, detail="Arquivo não encontrado")
    file_info = course_files.files[file_index]
    return {
        "status": "download_initiated",
        "file": file_info,
        "message": "Download será implementado em breve",
    }
