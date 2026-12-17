"""Rotas de admin: upload de materiais, limites de tokens."""
import logging
import ssl
import uuid
from pathlib import Path
from urllib.parse import unquote

import httpx
from bs4 import BeautifulSoup
from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, UploadFile

from app.config import DATA_DIR, SHARED_DIR_NAME
from app.config import PROFESSOR_DEV_IDS, ADMIN_UPLOADERS, ADMIN_USER
from app.services.materials_service import list_subject_files
from app.schemas import UploadRequest, UrlUploadRequest, SetTokenLimitRequest, InnovationDecisionRequest
from app.security import require_material_manager, require_professor_or_admin, sanitize_filename, validate_path_component, validate_subject_component, validate_url
from app.services.subject_resolver import resolve_subject
from app.services.subject_aliases import SubjectAliases, folder_name
from app.services.professor_service import get_professor_subjects
from app.services.questions_service import get_subjects_with_questions
from app.services.analytics_service import get_analytics_by_subject
from app.services.innovation_service import build_subject_innovation_suggestions, save_intervention_feedback
from app.services.rag_service import (
    get_all_subjects_in_system,
    invalidate_shared,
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


def _global_manager(uid: str) -> bool:
    return uid == "admin" or uid.lower() in {ADMIN_USER.lower(), *ADMIN_UPLOADERS, *PROFESSOR_DEV_IDS}


def _has_analytics_scope(uid: str, subject: str) -> bool:
    return uid == "admin" or uid.lower() in {ADMIN_USER.lower(), *PROFESSOR_DEV_IDS} or any(
        resolve_subject(raw).subject_ref == resolve_subject(subject).subject_ref
        for raw in get_professor_subjects(uid)
    )


def _material_catalog(uid: str) -> tuple[SubjectAliases, list[str]]:
    assigned = get_professor_subjects(uid)
    aliases = SubjectAliases(set(get_all_subjects_in_system()) | set(assigned))
    subjects = aliases.representatives()
    if _global_manager(uid):
        return aliases, subjects
    refs = [resolve_subject(aliases.preferred(raw)) for raw in assigned]
    return aliases, [raw for raw in subjects if any(
        target.subject_ref == ref.subject_ref or (
            not target.sigaa_code and not target.class_section and target.subject_key == ref.subject_key
        )
        for target in [resolve_subject(raw)] for ref in refs
    )]


def _material_subjects(uid: str) -> list[str]:
    return _material_catalog(uid)[1]


def _require_destination(uid: str, raw: str) -> str:
    requested = validate_subject_component(raw)
    aliases, allowed = _material_catalog(uid)
    # Resolve only names actually present in the catalog, or their exact normalized spellings.
    known = {folder_name(item).casefold() for item in aliases.names}
    if folder_name(requested).casefold() not in known:
        raise HTTPException(403, "Disciplina não autorizada ou inexistente.")
    for item in allowed:
        if aliases.key(item) == aliases.key(requested):
            return folder_name(item)
    raise HTTPException(403, "Disciplina não autorizada ou inexistente.")


@router.get("/backoffice")
def get_backoffice(user_id: str = Depends(require_material_manager)):
    if not _global_manager(user_id):
        raise HTTPException(403, "Acesso à gestão global restrito.")
    report = get_backoffice_stats()
    report.get("users", {}).pop("list", None)
    report.get("documents", {}).get("users", {}).pop("by_user", None)
    # Collection names may include individual account IDs.
    report.get("indexing", {}).pop("chromadb_collections", None)
    return report


@router.get("/subjects")
def admin_list_subjects(user_id: str = Depends(require_material_manager)):
    return {"subjects": _material_subjects(user_id), "global_management": _global_manager(user_id)}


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
        subjects = available if user_id.lower() in PROFESSOR_DEV_IDS else prof_subjects

    if subject:
        if not _has_analytics_scope(user_id, subject):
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
            "top_questions": [],
            "by_category": data["by_category"],
            "by_period": [{"date": item["date"], "count": item["count"]} for item in data["by_period"]],
            "by_week": [{k: item[k] for k in ("week_start", "week_end", "label", "count") if k in item} for item in data["by_week"]],
            "questions_sample": [],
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
        if not _has_analytics_scope(user_id, subject):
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
    subject = validate_subject_component(body.subject)
    if not _has_analytics_scope(user_id, subject):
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


@router.post("/material")
def upload_material(
    background_tasks: BackgroundTasks,
    body: UploadRequest,
    user_id: str = Depends(require_material_manager),
):
    user_id = validate_path_component(user_id)
    subject = _require_destination(user_id, body.subject)
    filename = sanitize_filename(body.filename) or "sem_nome"
    if filename in {".", ".."}:
        raise HTTPException(400, "Nome de arquivo inválido.")

    target_dir = DATA_DIR / user_id / subject
    target_dir.mkdir(parents=True, exist_ok=True)
    target_path = target_dir / filename
    target_path.write_text(body.content, encoding="utf-8")

    invalidate_shared(subject)
    background_tasks.add_task(trigger_index_user_subject, user_id, subject)
    logger.info("Material salvo em %s", target_path)
    return {"status": "ok", "indexing_status": "in_progress", "subject": subject, "file": str(target_path)}


SUPPORTED_EXTENSIONS = {".pdf", ".txt", ".md"}


@router.get("/subjects/{subject}/files")
def admin_list_subject_files(subject: str, user_id: str = Depends(require_material_manager)):
    """Lista arquivos de uma matéria (shared + pasta do usuário). Acesso admin/uploader."""
    user_id = validate_path_component(user_id)
    subject = _require_destination(user_id, subject)
    return {"files": list_subject_files(user_id, subject)}


@router.post("/upload-file")
async def upload_file(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    course_id: str = Form(...),
    course_name: str = Form(...),
    user_id: str = Depends(require_material_manager),
):
    user_id = validate_path_component(user_id)
    course_name = _require_destination(user_id, course_name)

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


@router.post("/upload-url")
async def upload_from_url(
    background_tasks: BackgroundTasks,
    body: UrlUploadRequest,
    user_id: str = Depends(require_material_manager),
):
    user_id = validate_path_component(user_id)
    course_name = _require_destination(user_id, body.course_name)
    validate_url(body.url)

    parsed = __import__("urllib.parse", fromlist=["urlparse"]).urlparse(body.url)
    filename = body.filename or Path(unquote(parsed.path)).name or "documento"

    target_dir = DATA_DIR / SHARED_DIR_NAME / course_name
    target_dir.mkdir(parents=True, exist_ok=True)

    try:
        async with httpx.AsyncClient(timeout=60.0, follow_redirects=True, verify=ssl.create_default_context()) as client:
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
        if "CERTIFICATE_VERIFY_FAILED" in str(e):
            raise HTTPException(400, "Não foi possível verificar o certificado TLS do site. Use um endereço com certificado válido ou envie o arquivo diretamente.")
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
