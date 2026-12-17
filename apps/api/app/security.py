"""Segurança: JWT, validação de paths, SSRF, autenticação."""
import base64
import re
from datetime import datetime, timedelta
from typing import Optional
from urllib.parse import urlparse

from fastapi import Header, HTTPException, status

from app.config import APP_ENV, ADMIN_PASS, ADMIN_USER, ADMIN_UPLOADERS, SECRET_KEY, JWT_ALGORITHM, JWT_EXPIRE_HOURS

try:
    from jose import jwt
except ImportError:
    jwt = None  # type: ignore


def _check_admin(user: str, password: str) -> None:
    if not (ADMIN_PASS and user == ADMIN_USER and password == ADMIN_PASS):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Credenciais inválidas",
        )


def require_admin(
    authorization: Optional[str] = Header(None),
    x_admin_user: Optional[str] = Header(None),
    x_admin_pass: Optional[str] = Header(None),
) -> bool:
    """Valida admin via Basic Auth ou headers X-Admin-User/X-Admin-Pass."""
    if isinstance(authorization, str) and authorization.lower().startswith("basic "):
        try:
            decoded = base64.b64decode(authorization.split(" ", 1)[1]).decode()
            user, pwd = decoded.split(":", 1)
            _check_admin(user, pwd)
            return True
        except Exception:
            pass
    if isinstance(x_admin_user, str) and isinstance(x_admin_pass, str):
        _check_admin(x_admin_user, x_admin_pass)
        return True
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="Credenciais inválidas",
    )


def require_professor_or_admin(
    authorization: Optional[str] = Header(None),
    x_admin_user: Optional[str] = Header(None),
    x_admin_pass: Optional[str] = Header(None),
) -> str:
    """
    Permite acesso se: (a) admin OU (b) professor (PROFESSOR_DEV_IDS ou professor_subjects).
    Retorna user_id para uso na rota. Admin sem user_id retorna 'admin'.
    """
    from app.services.professor_service import is_professor_of

    # 1. Admin
    if isinstance(authorization, str) and authorization.lower().startswith("basic "):
        try:
            decoded = base64.b64decode(authorization.split(" ", 1)[1]).decode()
            user, pwd = decoded.split(":", 1)
            _check_admin(user, pwd)
            return "admin"
        except Exception:
            pass
    if isinstance(x_admin_user, str) and isinstance(x_admin_pass, str):
        try:
            _check_admin(x_admin_user, x_admin_pass)
            return "admin"
        except HTTPException:
            pass

    # 2. Professor authenticated by a verified bearer token. Unlike chat's
    # compatibility dependency, analytics cannot trust a caller-provided ID.
    user_id = None
    if authorization and authorization.lower().startswith("bearer "):
        token = authorization.split(" ", 1)[1]
        user_id = decode_token(token)

    if user_id and is_professor_of(user_id):
        return user_id

    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="Acesso restrito a professores ou administradores.",
    )


def require_verified_user(authorization: Optional[str] = Header(None)) -> str:
    if isinstance(authorization, str) and authorization.lower().startswith("bearer "):
        return validate_path_component(decode_token(authorization.split(" ", 1)[1]))
    raise HTTPException(401, "Login necessário.")


def require_material_manager(
    authorization: Optional[str] = Header(None),
    x_admin_user: Optional[str] = Header(None),
    x_admin_pass: Optional[str] = Header(None),
) -> str:
    from app.services.professor_service import is_professor_of

    authorization = authorization if isinstance(authorization, str) else None
    try:
        if ADMIN_PASS and ((authorization and authorization.lower().startswith("basic "))
                           or (isinstance(x_admin_user, str) and isinstance(x_admin_pass, str))):
            require_admin(authorization, x_admin_user, x_admin_pass)
            return "admin"
    except HTTPException:
        pass
    try:
        uid = require_verified_user(authorization)
        if uid.lower() in ADMIN_UPLOADERS or is_professor_of(uid):
            return uid
    except HTTPException:
        pass
    raise HTTPException(403, "Acesso restrito à gestão de materiais.")


def require_admin_or_uploader(
    authorization: Optional[str] = Header(None),
    x_admin_user: Optional[str] = Header(None),
    x_admin_pass: Optional[str] = Header(None),
    x_user_id: Optional[str] = Header(None),
) -> bool:
    require_material_manager(authorization, x_admin_user, x_admin_pass)
    return True


def create_token(user_id: str) -> str:
    """Cria JWT para o usuário."""
    if not jwt:
        raise HTTPException(
            status_code=500,
            detail="python-jose não instalado. Instale: pip install python-jose[cryptography]",
        )
    payload = {
        "sub": user_id,
        "exp": datetime.utcnow() + timedelta(hours=JWT_EXPIRE_HOURS),
        "iat": datetime.utcnow(),
    }
    return jwt.encode(payload, SECRET_KEY, algorithm=JWT_ALGORITHM)


def decode_token(token: str) -> str:
    """Decodifica JWT e retorna user_id."""
    if not jwt:
        raise HTTPException(status_code=500, detail="python-jose não instalado")
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[JWT_ALGORITHM])
        return payload["sub"]
    except Exception:
        raise HTTPException(
            status_code=401,
            detail="Token inválido ou expirado",
        )


def require_user_id(
    authorization: Optional[str] = Header(None),
    x_user_id: Optional[str] = Header(None),
) -> str:
    """
    Aceita token JWT (Authorization: Bearer ...) ou X-User-Id para compatibilidade.
    Em produção, prefira apenas JWT.
    """
    if authorization and authorization.lower().startswith("bearer "):
        token = authorization.split(" ", 1)[1]
        try:
            return decode_token(token)
        except HTTPException:
            # Compatibilidade: se token falhar, tenta X-User-Id (ambientes dev)
            pass
    if APP_ENV not in ("prod", "production") and x_user_id:
        # Valida formato para evitar path traversal
        user_id = validate_path_component(x_user_id)
        if user_id:
            return user_id
    raise HTTPException(
        status_code=400,
        detail="Header Authorization: Bearer <token> ou X-User-Id obrigatório",
    )


def validate_path_component(name: str) -> str:
    """
    Valida componente de path (user_id, subject, filename) para evitar path traversal.
    Retorna o nome sanitizado ou levanta HTTPException.
    """
    if not name or not isinstance(name, str):
        raise HTTPException(status_code=400, detail="Nome inválido")
    name = name.strip()
    if not name:
        raise HTTPException(status_code=400, detail="Nome vazio")
    if ".." in name or "/" in name or "\\" in name:
        raise HTTPException(status_code=400, detail="Nome contém sequência proibida")
    if not re.match(r"^[a-zA-Z0-9_\-. ]+$", name):
        raise HTTPException(status_code=400, detail="Nome contém caracteres inválidos")
    return name


def validate_subject_component(name: str) -> str:
    """Allow Unicode letters and accents in discipline names, not arbitrary paths."""
    from app.services.subject_aliases import safe_subject_name
    if not isinstance(name, str) or not safe_subject_name(name.strip()):
        raise HTTPException(400, "Nome de disciplina contém caracteres inválidos.")
    return name.strip()


def sanitize_filename(name: str) -> str:
    """Sanitiza nome de arquivo para uso seguro."""
    return "".join(
        ch if ch.isalnum() or ch in ("-", "_", ".") else "_"
        for ch in name
    ).strip("_") or "sem_nome"


def validate_url(url: str) -> None:
    """Valida URL para evitar SSRF (URLs internas, file://, etc)."""
    try:
        parsed = urlparse(url)
    except Exception:
        raise HTTPException(status_code=400, detail="URL inválida")

    if parsed.scheme not in ("http", "https"):
        raise HTTPException(status_code=400, detail="Apenas HTTP/HTTPS permitidos")

    hostname = parsed.hostname
    if not hostname:
        raise HTTPException(status_code=400, detail="Host inválido")

    # Bloquear hostnames conhecidos internos
    blocked = ("localhost", "127.0.0.1", "0.0.0.0", "::1")
    if hostname.lower() in blocked:
        raise HTTPException(status_code=400, detail="URLs internas não são permitidas")

    # Bloquear IPs privados
    try:
        import ipaddress
        ip = ipaddress.ip_address(hostname)
        if ip.is_private or ip.is_loopback or ip.is_link_local:
            raise HTTPException(status_code=400, detail="URLs internas não são permitidas")
    except ValueError:
        pass  # hostname não é IP
