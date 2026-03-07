"""Rotas de admin: upload de materiais, limites de tokens."""
import logging
import uuid
from pathlib import Path
from urllib.parse import unquote

import httpx
from bs4 import BeautifulSoup
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile

from app.config import DATA_DIR, SHARED_DIR_NAME
from app.schemas import UploadRequest, UrlUploadRequest, SetTokenLimitRequest
from app.security import require_admin_or_uploader, require_user_id, sanitize_filename, validate_path_component, validate_url
from app.services.rag_service import invalidate_shared
from app.services.token_service import (
    get_all_limits,
    get_user_daily_limit,
    get_user_usage_today,
    set_user_daily_limit,
    reset_user_usage,
    check_token_limit,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/admin", tags=["admin"], dependencies=[Depends(require_admin_or_uploader)])


@router.post("/material")
def upload_material(body: UploadRequest, user_id: str = Depends(require_user_id)):
    user_id = validate_path_component(user_id)
    subject = validate_path_component(body.subject)
    filename = sanitize_filename(body.filename) or "sem_nome"

    target_dir = DATA_DIR / user_id / subject
    target_dir.mkdir(parents=True, exist_ok=True)
    target_path = target_dir / filename
    target_path.write_text(body.content, encoding="utf-8")

    invalidate_shared(subject)
    logger.info("Material salvo em %s", target_path)
    return {"status": "ok", "subject": subject, "file": str(target_path)}


def _normalize_subject_for_folder(name: str) -> str:
    """Normaliza nome para corresponder às pastas do SIGAA (ex: CALCULO I -> CALCULO_I)."""
    return name.replace(" ", "_").strip("_")


SUPPORTED_EXTENSIONS = {".pdf", ".txt", ".md"}


@router.get("/subjects/{subject}/files")
def list_subject_files(subject: str, user_id: str = Depends(require_user_id)):
    """Lista arquivos de uma matéria (shared + pasta do usuário)."""
    user_id = validate_path_component(user_id)
    subject = validate_path_component(subject)
    subject_norm = _normalize_subject_for_folder(subject)
    # Tentar variações (CALCULO_I vs CALCULO I) para compatibilidade
    candidates = [subject_norm, subject_norm.replace("_", " "), subject.replace(" ", "_")]

    files: list[dict] = []
    seen_names: set[str] = set()
    seen_dirs: set[str] = set()

    def add_from_dir(base_dir: Path, subject_folder: str) -> None:
        target = base_dir / subject_folder
        if not target.exists() or not target.is_dir():
            return
        if str(target) in seen_dirs:
            return
        seen_dirs.add(str(target))
        for path in sorted(target.glob("**/*")):
            if path.is_file() and path.suffix.lower() in SUPPORTED_EXTENSIONS:
                name = path.name
                if name in seen_names:
                    continue
                seen_names.add(name)
                ext = path.suffix.lower()
                tipo = ext[1:].upper() if len(ext) > 1 else "TXT"
                files.append({
                    "id": str(uuid.uuid4()),
                    "nome": name,
                    "tipo": tipo,
                    "url": str(path),
                    "course_id": f"local_{subject_norm.lower()}",
                    "course_name": subject_norm.replace("_", " "),
                    "compartilhado": base_dir.name == SHARED_DIR_NAME,
                })

    for cand in candidates:
        add_from_dir(DATA_DIR / SHARED_DIR_NAME, cand)
    for cand in candidates:
        add_from_dir(DATA_DIR / user_id, cand)

    return {"files": files}


@router.post("/upload-file")
async def upload_file(
    file: UploadFile = File(...),
    course_id: str = Form(...),
    course_name: str = Form(...),
    user_id: str = Depends(require_user_id),
):
    user_id = validate_path_component(user_id)
    course_name = validate_path_component(course_name)
    course_name = _normalize_subject_for_folder(course_name)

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
    return {
        "status": "ok",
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
async def upload_from_url(body: UrlUploadRequest, user_id: str = Depends(require_user_id)):
    user_id = validate_path_component(user_id)
    course_name = validate_path_component(body.course_name)
    course_name = _normalize_subject_for_folder(course_name)
    validate_url(body.url)

    parsed = __import__("urllib.parse", fromlist=["urlparse"]).urlparse(body.url)
    filename = body.filename or Path(unquote(parsed.path)).name or "documento"

    target_dir = DATA_DIR / SHARED_DIR_NAME / course_name
    target_dir.mkdir(parents=True, exist_ok=True)

    try:
        async with httpx.AsyncClient(timeout=60.0, follow_redirects=True) as client:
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
    return {
        "status": "ok",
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


