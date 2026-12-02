"""Serviço de login SIGAA (executa script Node para validar credenciais)."""
import json
import logging
import os
import re
import subprocess
from pathlib import Path
from typing import Any, Dict

from fastapi import HTTPException

from app.config import DATA_DIR
from app.schemas import SigaaLoginRequest
from app.services import learning_store
from app.services.materials_service import _normalize_subject_for_folder
from app.services.rag_service import invalidate_user

logger = logging.getLogger(__name__)

_INVISIBLE_CHARS = dict.fromkeys(map(ord, "\u200b\u200c\u200d\u2060\ufeff"), None)


def _clean_arg(value: str | None) -> str:
    return (value or "").translate(_INVISIBLE_CHARS).strip()


def _resolve_node_binary() -> str:
    node_env = os.getenv("NODE_BIN")
    if node_env and Path(node_env).exists():
        return node_env
    candidates = [
        "node",
        "/usr/bin/node",
        "/bin/node",
        "/usr/local/bin/node",
        "/mnt/c/Program Files/nodejs/node.exe",
        "C:\\Program Files\\nodejs\\node.exe",
    ]
    for c in candidates:
        if Path(c).exists():
            return c
    raise HTTPException(
        status_code=500,
        detail="NodeJS nao encontrado. Defina NODE_BIN ou instale node.",
    )


def _to_windows_path(path_str: str) -> str:
    if path_str.startswith("/mnt/") and len(path_str) > 6:
        drive = path_str[5]
        rest = path_str[7:]
        win_sep = "\\"
        return f"{drive.upper()}:{win_sep}{rest.replace('/', win_sep)}"
    return path_str


def ensure_login_subject_dirs(user_id: str, courses: list[str]) -> None:
    user_dir = DATA_DIR / _clean_arg(user_id)
    user_dir.mkdir(parents=True, exist_ok=True)
    enrolled: list[str] = []
    for course in courses:
        name = _clean_arg(course)
        if not name or name.startswith("_"):
            continue
        safe_name = _normalize_subject_for_folder(name.replace("/", "_").replace("\\", "_"))
        if not safe_name:
            continue
        (user_dir / safe_name).mkdir(parents=True, exist_ok=True)
        enrolled.append(safe_name)

    enrolled_path = user_dir / "_enrolled.json"
    enrolled_path.write_text(
        json.dumps({"subjects": enrolled}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def format_sigaa_subprocess_failure(stdout: str | None, stderr: str | None) -> str:
    """Monta mensagem de falha a partir das linhas de log do sigaa_sync.js."""
    parts: list[str] = []
    for text in (stderr, stdout):
        if not text:
            continue
        for line in text.splitlines():
            stripped = line.strip()
            if not stripped:
                continue
            if stripped.startswith("sigaa sync failed"):
                parts.append(stripped)
            elif "[sigaa_sync]" in stripped:
                parts.append(stripped)
    if parts:
        return "\n".join(parts[-40:])
    fallback = (stderr or stdout or "").strip()
    if fallback:
        return fallback[-8000:]
    return "Falha desconhecida ao executar sigaa_sync.js"


def normalize_sigaa_course_title(title: str) -> str:
    cleaned = re.sub(r"\s*[-–—]\s*\d{4}\.\d\b", "", title or "")
    cleaned = re.sub(r"\b\d{4}\.\d\s*[-–—]\s*", "", cleaned)
    cleaned = re.sub(r"\s*\(\s*\d{4}\.\d\s*\)\s*", " ", cleaned)
    return re.sub(r"\s+", " ", cleaned).strip()


def _load_mapped_professor_subjects(user_id: str) -> list[str]:
    path = DATA_DIR / "professor_subjects.json"
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        logger.warning("Falha ao carregar professor_subjects.json para login dev")
        return []
    subjects = data.get(user_id.lower(), [])
    if not isinstance(subjects, list):
        return []
    return [str(subject).strip() for subject in subjects if str(subject).strip()]


def _is_dev_teacher_login(username: str, password: str, mode: str) -> bool:
    app_env = os.getenv("APP_ENV", "development").strip().lower()
    if app_env in {"prod", "production"} or mode != "login":
        return False
    dev_user = os.getenv("DEV_TEACHER_USER", "professor.teste").strip().lower()
    dev_password = os.getenv("DEV_TEACHER_PASSWORD", "teste123")
    return bool(dev_user and username.lower() == dev_user and password == dev_password)


def _run_dev_teacher_login(user_id: str, username: str) -> Dict[str, Any]:
    courses = _load_mapped_professor_subjects(username)
    if not courses:
        raise HTTPException(
            status_code=500,
            detail="Professor de teste sem materias cadastradas em professor_subjects.json.",
        )

    ensure_login_subject_dirs(user_id, courses)
    invalidate_user(user_id)
    learning_store.init_learning_store()
    student = learning_store.upsert_student(
        student_id=user_id,
        sigaa_user_id=username,
        name=os.getenv("DEV_TEACHER_NAME", "Professor Teste"),
        role="teacher",
        subjects=courses,
    )
    return {
        "user_name": student["name"],
        "courses": courses,
        "role": "teacher",
        "profile_id": student["profile_id"],
        "dev_login": True,
    }


def run_sigaa_login(body: SigaaLoginRequest, mode: str = "login") -> Dict[str, Any]:
    """
    Executa sigaa_sync.js em modo login para validar credenciais e listar matérias.
    Não sobrescreve NODE_BIN - usa variável de ambiente se definida.
    """
    script_path = Path(__file__).parent.parent.parent / "sigaa_sync.js"
    if not script_path.exists():
        raise HTTPException(
            status_code=500,
            detail="Script sigaa_sync.js nao encontrado.",
        )

    institution = _clean_arg(body.institution) or "UFPB"
    sigaa_url = _clean_arg(body.url) or "https://sigaa.ufpb.br"
    username = _clean_arg(body.username)
    user_id = _clean_arg(body.user_id)
    if _is_dev_teacher_login(username, body.password, mode):
        return _run_dev_teacher_login(user_id, username)

    node_cmd = _resolve_node_binary()
    script_arg = str(script_path)
    data_dir_arg = str(DATA_DIR)
    if node_cmd.lower().endswith("node.exe"):
        script_arg = _to_windows_path(script_arg)
        data_dir_arg = _to_windows_path(data_dir_arg)

    # Credenciais via env para nao expor em ps.
    env = dict(os.environ)
    env["SIGAA_USERNAME"] = username
    env["SIGAA_PASSWORD"] = body.password

    cmd = [
        node_cmd,
        script_arg,
        f"--user-id={user_id}",
        f"--username={username}",
        f"--url={sigaa_url}",
        f"--institution={institution}",
        f"--data-dir={data_dir_arg}",
        f"--mode={mode}",
    ]

    logger.info("Executando sigaa_sync mode=%s user_id=%s", mode, body.user_id)

    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            check=True,
            timeout=300,
            env=env,
        )
    except subprocess.CalledProcessError as exc:
        msg = format_sigaa_subprocess_failure(exc.stdout, exc.stderr)
        logger.error("Falha sigaa_sync stdout=%s stderr=%s", exc.stdout, exc.stderr)
        if "Invalid credentials" in msg or "Credenciais recusadas" in msg:
            raise HTTPException(status_code=401, detail="Credenciais SIGAA invalidas.")
        raise HTTPException(status_code=500, detail=f"Falha SIGAA:\n{msg}")
    except subprocess.TimeoutExpired:
        raise HTTPException(status_code=500, detail="Timeout ao sincronizar SIGAA")

    user_name = "Usuário"
    role = "student"
    courses = []
    if result.stdout:
        for line in result.stdout.split("\n"):
            if line.startswith("USER_NAME:"):
                user_name = line.split("USER_NAME:", 1)[1].strip()
            elif line.startswith("USER_ROLE:"):
                parsed_role = line.split("USER_ROLE:", 1)[1].strip().lower()
                role = parsed_role if parsed_role in {"student", "teacher"} else "student"
            elif line.startswith("COURSES:"):
                cs = line.split("COURSES:", 1)[1].strip()
                courses = [normalize_sigaa_course_title(c) for c in cs.split(",") if normalize_sigaa_course_title(c)] if cs else []

    ensure_login_subject_dirs(body.user_id, courses)
    invalidate_user(body.user_id)

    enrolled_path = DATA_DIR / _clean_arg(body.user_id) / "_enrolled.json"
    if enrolled_path.exists():
        try:
            enrolled = json.loads(enrolled_path.read_text(encoding="utf-8"))
            courses = [s for s in enrolled.get("subjects", []) if isinstance(s, str) and s.strip()]
        except (OSError, json.JSONDecodeError):
            pass

    learning_store.init_learning_store()
    student = learning_store.upsert_student(
        student_id=body.user_id,
        sigaa_user_id=username,
        name=user_name,
        role=role,
        subjects=courses,
    )

    return {
        "user_name": user_name,
        "courses": courses,
        "role": role,
        "profile_id": student["profile_id"],
    }
