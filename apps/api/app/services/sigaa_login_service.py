"""Serviço de login SIGAA (executa script Node para validar credenciais)."""
import logging
import os
import subprocess
from pathlib import Path
from typing import Any, Dict

from fastapi import HTTPException

from app.config import DATA_DIR
from app.schemas import SigaaLoginRequest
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
        return f"{drive.upper()}:\\{rest.replace('/', '\\\\')}"
    return path_str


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
    node_cmd = _resolve_node_binary()
    script_arg = str(script_path)
    data_dir_arg = str(DATA_DIR)
    if node_cmd.lower().endswith("node.exe"):
        script_arg = _to_windows_path(script_arg)
        data_dir_arg = _to_windows_path(data_dir_arg)

    # Credenciais via env para não expor em ps (opcional - script ainda aceita args)
    env = dict(os.environ)
    env["SIGAA_USERNAME"] = username
    env["SIGAA_PASSWORD"] = body.password

    cmd = [
        node_cmd,
        script_arg,
        f"--user-id={user_id}",
        f"--username={username}",
        f"--password={body.password}",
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
        msg = exc.stderr or exc.stdout or ""
        logger.error("Falha sigaa_sync stdout=%s stderr=%s", exc.stdout, exc.stderr)
        if "Invalid credentials" in msg:
            raise HTTPException(status_code=401, detail="Credenciais SIGAA invalidas.")
        raise HTTPException(status_code=500, detail=f"Falha SIGAA: {msg}")
    except subprocess.TimeoutExpired:
        raise HTTPException(status_code=500, detail="Timeout ao sincronizar SIGAA")

    user_name = "Usuário"
    courses = []
    if result.stdout:
        for line in result.stdout.split("\n"):
            if line.startswith("USER_NAME:"):
                user_name = line.split("USER_NAME:", 1)[1].strip()
            elif line.startswith("COURSES:"):
                cs = line.split("COURSES:", 1)[1].strip()
                courses = cs.split(",") if cs else []

    invalidate_user(body.user_id)
    return {"user_name": user_name, "courses": courses}
