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
from app.services.rag_service import invalidate_user
from app.services.subject_service import build_subject_record, get_user_portal_type, save_user_profile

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
        return f"{drive.upper()}:\\{rest.replace('/', '\\\\')}"
    return path_str


def ensure_login_subject_dirs(user_id: str, courses: list[str]) -> None:
    user_dir = DATA_DIR / _clean_arg(user_id)
    user_dir.mkdir(parents=True, exist_ok=True)
    enrolled: list[dict[str, str]] = []
    seen: set[str] = set()
    for course in courses:
        name = _clean_arg(course)
        if not name or name.startswith("_"):
            continue
        record = build_subject_record(name)
        folder_name = record["id"]
        if folder_name in seen:
            continue
        seen.add(folder_name)
        (user_dir / folder_name).mkdir(parents=True, exist_ok=True)
        enrolled.append(record)

    enrolled_path = user_dir / "_enrolled.json"
    enrolled_path.write_text(
        json.dumps({"subjects": enrolled}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def normalize_sigaa_course_title(title: str) -> str:
    cleaned = re.sub(r"\s*[-–—]\s*\d{4}\.\d\b", "", title or "")
    cleaned = re.sub(r"\b\d{4}\.\d\s*[-–—]\s*", "", cleaned)
    cleaned = re.sub(r"\s*\(\s*\d{4}\.\d\s*\)\s*", " ", cleaned)
    return re.sub(r"\s+", " ", cleaned).strip()


def _parse_sigaa_login_stdout(stdout: str) -> dict[str, Any]:
    """Extrai nome, cargo e matérias da saída do sigaa_sync.js (modo login)."""
    user_name = "Usuário"
    role: str | None = None
    portal_type: str | None = None
    courses: list[str] = []

    for line in stdout.split("\n"):
        if line.startswith("USER_NAME:"):
            user_name = line.split("USER_NAME:", 1)[1].strip() or user_name
        elif line.startswith("USER_ROLE:"):
            parsed = line.split("USER_ROLE:", 1)[1].strip().lower()
            if parsed in {"student", "teacher"}:
                role = parsed
        elif line.startswith("USER_PORTAL_TYPE:"):
            parsed = line.split("USER_PORTAL_TYPE:", 1)[1].strip().lower()
            if parsed in {"student", "teacher"}:
                portal_type = parsed
        elif line.startswith("COURSES:"):
            cs = line.split("COURSES:", 1)[1].strip()
            courses = [
                normalize_sigaa_course_title(c)
                for c in cs.split(",")
                if normalize_sigaa_course_title(c)
            ] if cs else []

    return {
        "user_name": user_name,
        "role": role,
        "portal_type": portal_type,
        "courses": courses,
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
    portal_type = body.portal_type if body.portal_type in {"student", "teacher"} else "student"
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
        f"--portal-type={portal_type}",
    ]

    logger.info(
        "Executando sigaa_sync mode=%s user_id=%s portal=%s",
        mode,
        body.user_id,
        portal_type,
    )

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
        msg = exc.stderr or exc.stdout or ""
        logger.error("Falha sigaa_sync stdout=%s stderr=%s", exc.stdout, exc.stderr)
        if "Invalid credentials" in msg:
            raise HTTPException(status_code=401, detail="Credenciais SIGAA invalidas.")
        raise HTTPException(status_code=500, detail=f"Falha SIGAA: {msg}")
    except subprocess.TimeoutExpired:
        raise HTTPException(status_code=500, detail="Timeout ao sincronizar SIGAA")

    parsed = _parse_sigaa_login_stdout(result.stdout or "")
    user_name = parsed["user_name"]
    role = parsed["role"]
    confirmed_portal = parsed["portal_type"] or role

    if not role:
        raise HTTPException(
            status_code=500,
            detail="SIGAA não retornou o vínculo do usuário (USER_ROLE ausente).",
        )
    if confirmed_portal and confirmed_portal != portal_type:
        raise HTTPException(
            status_code=400,
            detail=(
                f"O SIGAA confirmou o vínculo '{confirmed_portal}', "
                f"mas o portal selecionado foi '{portal_type}'."
            ),
        )
    if role != portal_type:
        raise HTTPException(
            status_code=400,
            detail=(
                f"O cargo retornado pelo SIGAA ('{role}') não corresponde "
                f"ao portal selecionado ('{portal_type}')."
            ),
        )

    courses = parsed["courses"]

    ensure_login_subject_dirs(body.user_id, courses)
    save_user_profile(body.user_id, role, user_name, portal_type=portal_type)
    invalidate_user(body.user_id)

    enrolled_path = DATA_DIR / _clean_arg(body.user_id) / "_enrolled.json"
    if enrolled_path.exists():
        try:
            enrolled = json.loads(enrolled_path.read_text(encoding="utf-8"))
            courses = enrolled.get("subjects", [])
        except (OSError, json.JSONDecodeError):
            pass

    return {"user_name": user_name, "courses": courses, "role": role, "portal_type": portal_type}
