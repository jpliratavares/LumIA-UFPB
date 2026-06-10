"""Rotas de admin: upload de materiais, limites de tokens."""
import logging
import uuid
from pathlib import Path
from urllib.parse import unquote

import httpx
from bs4 import BeautifulSoup
from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, UploadFile

from app.config import DATA_DIR, SHARED_DIR_NAME
from app.config import PROFESSOR_DEV_IDS
from app.services.materials_service import list_subject_files
from app.schemas import UploadRequest, UrlUploadRequest, SetTokenLimitRequest, InnovationDecisionRequest
from app.security import require_admin_or_uploader, require_platform_admin, require_professor_or_admin, require_user_id, sanitize_filename, validate_path_component, validate_url
from app.services.professor_service import get_professor_subjects, is_professor_of
from app.services.rbac_service import is_master_admin
from app.services.test_mode_service import apply_test_mode_filter_ids, get_test_mode
from app.services.subject_service import canonical_subject_key, find_matching_subject
from app.services.questions_service import get_subjects_with_questions
from app.services.analytics_service import get_analytics_by_subject
from app.services.innovation_service import build_subject_innovation_suggestions, save_intervention_feedback
from app.services.rag_service import (
    get_all_subjects_in_system,
    invalidate_shared,
    list_subjects,
    trigger_index_subject,
    trigger_index_user_subject,
)
from app.services.backoffice_service import get_backoffice_stats
from app.services.token_service import (
    get_all_limits,
    get_user_daily_limit,
    get_user_usage_today,
    set_user_daily_limit,
    reset_user_usage,
    check_token_limit,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/admin", tags=["admin"])


def _admin_deps():
    return Depends(require_admin_or_uploader)


def _platform_admin_deps():
    return Depends(require_platform_admin)


def _resolve_upload_subject(user_id: str, course_name: str) -> str:
    canonical = canonical_subject_key(course_name)
    if is_master_admin(user_id):
        return canonical
    if not is_professor_of(user_id, course_name) and not is_professor_of(user_id, canonical):
        raise HTTPException(
            status_code=403,
            detail="Você só pode enviar conteúdo para matérias que leciona.",
        )
    allowed = get_professor_subjects(user_id) or list_subjects(user_id)
    matched = find_matching_subject(canonical, allowed) or find_matching_subject(course_name, allowed)
    if not matched and not is_professor_of(user_id):
        raise HTTPException(status_code=403, detail="Matéria não autorizada para upload.")
    return canonical


@router.get("/backoffice", dependencies=[Depends(require_platform_admin)])
def get_backoffice():
    """Métricas gerais do LumIA: documentos indexados, chunks, usuários, perguntas, tokens."""
    return get_backoffice_stats()


@router.get("/subjects")
def admin_list_subjects(user_id: str = Depends(require_platform_admin)):
    """Lista matérias do sistema (shared + usuários). Respeita modo de teste do admin."""
    subjects = get_all_subjects_in_system()
    state = get_test_mode(user_id)
    if state.get("enabled") and state.get("subject_id"):
        subjects = apply_test_mode_filter_ids(user_id, subjects)
    return {"subjects": subjects}


@router.get("/analytics")
def get_analytics(
    user_id: str = Depends(require_professor_or_admin),
    subject: str | None = None,  # query param: filtrar por matéria
    period: str | None = None,  # "7", "30" ou "90" dias
):
    """
    Retorna analytics completo por matéria: total_questions, unique_users,
    top_questions (clusterizados), by_category, by_period (com dúvida mais frequente/dia),
    by_week (com dúvida mais frequente/semana),
    questions_sample.
    period: 7, 30 ou 90 dias (default 30).
    Acesso: admin ou professor (PROFESSOR_DEV_IDS em dev).
    """
    available = get_subjects_with_questions()
    if user_id == "admin":
        subjects = available
    else:
        prof_subjects = get_professor_subjects(user_id)
        subjects = prof_subjects if prof_subjects else available

    if subject:
        if user_id != "admin" and not is_professor_of(user_id, subject):
            raise HTTPException(status_code=403, detail="Sem acesso a esta matéria")
        subjects = [subject] if subject in available else []

    days_map = {"7": 7, "30": 30, "90": 90}
    days = days_map.get(period or "30", 30)

    result = []
    for subj in subjects:
        data = get_analytics_by_subject(subj, days=days)
        result.append({
            "subject": data["subject"],
            "total_questions": data["total_questions"],
            "unique_users": data["unique_users"],
            "top_questions": data["top_questions"],
            "by_category": data["by_category"],
            "by_period": data["by_period"],
            "by_week": data["by_week"],
            "questions_sample": data["questions_sample"],
            "period_days": data.get("period_days", days),
        })
    return {"subjects": result}


@router.get("/analytics/innovation")
def get_innovation_analytics(
    user_id: str = Depends(require_professor_or_admin),
    subject: str | None = None,
    period: str | None = None,
):
    """
    Sugestões de intervenção pedagógica baseadas nas dúvidas recorrentes.
    Inclui materiais sugeridos (novos e existentes) e status da decisão do professor.
    """
    available = get_subjects_with_questions()
    if user_id == "admin":
        subjects = available
    else:
        prof_subjects = get_professor_subjects(user_id)
        # Em dev, professores em PROFESSOR_DEV_IDS podem testar com todas as matérias.
        if user_id.lower() in PROFESSOR_DEV_IDS:
            subjects = available
        else:
            # Para produção, evita fallback global e exige mapeamento explícito.
            subjects = prof_subjects if prof_subjects else []

    if subject:
        if user_id != "admin" and not is_professor_of(user_id, subject):
            raise HTTPException(status_code=403, detail="Sem acesso a esta matéria")
        subjects = [subject] if subject in available else []

    days_map = {"7": 7, "30": 30, "90": 90}
    days = days_map.get(period or "30", 30)

    result = []
    for subj in subjects:
        analytics = get_analytics_by_subject(subj, days=days)
        files = list_subject_files(user_id, subj)
        result.append(
            build_subject_innovation_suggestions(
                user_id=user_id,
                subject=subj,
                analytics=analytics,
                files=files,
            )
        )

    return {"subjects": result}


@router.post("/analytics/innovation/decision")
def post_innovation_decision(
    body: InnovationDecisionRequest,
    user_id: str = Depends(require_professor_or_admin),
):
    """Registra se o professor vai aplicar (ou não) a intervenção sugerida."""
    subject = validate_path_component(body.subject)
    if user_id != "admin" and not is_professor_of(user_id, subject):
        raise HTTPException(status_code=403, detail="Sem acesso a esta matéria")

    try:
        saved = save_intervention_feedback(
            user_id=user_id,
            subject=subject,
            suggestion_id=body.suggestion_id,
            decision=body.decision,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    return {"status": "ok", "feedback": saved}


@router.post("/material", dependencies=[Depends(require_admin_or_uploader)])
def upload_material(
    background_tasks: BackgroundTasks,
    body: UploadRequest,
    user_id: str = Depends(require_user_id),
):
    user_id = validate_path_component(user_id)
    subject = validate_path_component(body.subject)
    filename = sanitize_filename(body.filename) or "sem_nome"

    target_dir = DATA_DIR / user_id / subject
    target_dir.mkdir(parents=True, exist_ok=True)
    target_path = target_dir / filename
    target_path.write_text(body.content, encoding="utf-8")

    invalidate_shared(subject)
    background_tasks.add_task(trigger_index_user_subject, user_id, subject)
    logger.info("Material salvo em %s", target_path)
    return {"status": "ok", "indexing_status": "in_progress", "subject": subject, "file": str(target_path)}


def _normalize_subject_for_folder(name: str) -> str:
    """Normaliza nome para corresponder às pastas do SIGAA (ex: CALCULO I -> CALCULO_I)."""
    return name.replace(" ", "_").strip("_")


SUPPORTED_EXTENSIONS = {".pdf", ".txt", ".md"}


@router.get("/subjects/{subject}/files", dependencies=[Depends(require_admin_or_uploader)])
def admin_list_subject_files(subject: str, user_id: str = Depends(require_user_id)):
    """Lista arquivos de uma matéria (shared + pasta do usuário). Acesso admin/uploader."""
    user_id = validate_path_component(user_id)
    subject = validate_path_component(subject)
    return {"files": list_subject_files(user_id, subject)}


@router.post("/upload-file", dependencies=[Depends(require_admin_or_uploader)])
async def upload_file(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    course_id: str = Form(...),
    course_name: str = Form(...),
    user_id: str = Depends(require_user_id),
):
    user_id = validate_path_component(user_id)
    course_name = validate_path_component(course_name)
    course_name = _resolve_upload_subject(user_id, course_name)

    if not file.filename:
        raise HTTPException(status_code=400, detail="Nome do arquivo é obrigatório")

    allowed = {".pdf", ".txt"}
    ext = Path(file.filename).suffix.lower()
    if ext not in allowed:
        raise HTTPException(
            status_code=400,
            detail=f"Apenas PDF e TXT permitidos. Recebido: {ext}",
        )

    target_dir = DATA_DIR / SHARED_DIR_NAME / course_name
    target_dir.mkdir(parents=True, exist_ok=True)
    safe_name = sanitize_filename(Path(file.filename).stem) + ext
    target_path = target_dir / safe_name

    try:
        content = await file.read()
        target_path.write_bytes(content)
    except Exception as e:
        logger.exception("Erro ao salvar arquivo: %s", e)
        raise HTTPException(status_code=500, detail=f"Erro ao salvar: {e}")

    invalidate_shared(course_name)
    background_tasks.add_task(trigger_index_subject, course_name)
    return {
        "status": "ok",
        "indexing_status": "in_progress",
        "file": {
            "id": str(uuid.uuid4()),
            "nome": safe_name,
            "tipo": ext[1:].upper(),
            "url": str(target_path),
            "course_id": course_id,
            "course_name": course_name,
            "compartilhado": True,
        },
    }


@router.post("/upload-url", dependencies=[Depends(require_admin_or_uploader)])
async def upload_from_url(
    background_tasks: BackgroundTasks,
    body: UrlUploadRequest,
    user_id: str = Depends(require_user_id),
):
    user_id = validate_path_component(user_id)
    course_name = validate_path_component(body.course_name)
    course_name = _resolve_upload_subject(user_id, course_name)
    validate_url(body.url)

    parsed = __import__("urllib.parse", fromlist=["urlparse"]).urlparse(body.url)
    filename = body.filename or Path(unquote(parsed.path)).name or "documento"

    target_dir = DATA_DIR / SHARED_DIR_NAME / course_name
    target_dir.mkdir(parents=True, exist_ok=True)

    try:
        async with httpx.AsyncClient(timeout=None, follow_redirects=True) as client:
            response = await client.get(body.url)
            response.raise_for_status()
            content_type = response.headers.get("content-type", "").lower()

            if "application/pdf" in content_type or body.url.lower().endswith(".pdf"):
                ext = ".pdf"
                safe_name = sanitize_filename(Path(filename).stem) + ext
                target_path = target_dir / safe_name
                target_path.write_bytes(response.content)

            elif "text/plain" in content_type or body.url.lower().endswith(".txt"):
                ext = ".txt"
                safe_name = sanitize_filename(Path(filename).stem) + ext
                target_path = target_dir / safe_name
                target_path.write_text(response.text, encoding="utf-8")

            elif "text/html" in content_type or "html" in body.url.lower():
                soup = BeautifulSoup(response.content, "html.parser")
                for el in soup(["script", "style", "nav", "footer", "header", "aside", "form"]):
                    el.decompose()
                title = soup.find("title")
                if title and not body.filename:
                    filename = sanitize_filename(title.get_text().strip()[:100]) or "documento"
                main = soup.find("main") or soup.find("article") or soup.find("div", class_="content") or soup.body
                text = main.get_text(separator="\n", strip=True) if main else soup.get_text(separator="\n", strip=True)
                lines = [l.strip() for l in text.split("\n") if l.strip()]
                cleaned = "\n".join(lines)
                if not cleaned or len(cleaned) < 100:
                    raise ValueError("Conteúdo insuficiente da página")
                ext = ".txt"
                safe_name = sanitize_filename(Path(filename).stem) + ext
                target_path = target_dir / safe_name
                target_path.write_text(cleaned, encoding="utf-8")

            else:
                raise ValueError(f"Tipo não suportado: {content_type}")

    except httpx.HTTPError as e:
        raise HTTPException(status_code=400, detail=f"Erro ao baixar: {e}")
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.exception("Erro ao processar URL: %s", e)
        raise HTTPException(status_code=500, detail=f"Erro ao processar: {e}")

    invalidate_shared(course_name)
    background_tasks.add_task(trigger_index_subject, course_name)
    return {
        "status": "ok",
        "indexing_status": "in_progress",
        "file": {
            "id": str(uuid.uuid4()),
            "nome": safe_name,
            "tipo": ext[1:].upper(),
            "url": str(target_path),
            "course_id": body.course_id,
            "course_name": course_name,
            "compartilhado": True,
        },
    }
