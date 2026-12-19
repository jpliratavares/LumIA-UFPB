"""Local developer-only capability: separate JWT trust domain, no SIGAA or admin role."""
import hmac
import os
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import Header, HTTPException
from jose import jwt

DEV_USER = "developer.lumia"
AUDIENCE = "lumia-research-lab"
# Never use the normal (possibly default development) JWT signing key.
# Deliberately invalidates lab JWTs on API restart.
_LAB_KEY = secrets.token_urlsafe(48)


def enabled() -> bool:
    return (os.getenv("APP_ENV", "development").strip().lower() == "development"
            and os.getenv("LUMIA_LAB_ENABLED") == "1"
            and bool(os.getenv("LUMIA_LAB_PASSWORD")))


def login(password: str) -> str:
    if not enabled():
        raise HTTPException(404, "Login indisponível.")
    configured = os.environ["LUMIA_LAB_PASSWORD"]
    if not hmac.compare_digest(password.encode(), configured.encode()):
        raise HTTPException(401, "Credenciais inválidas.")
    now = datetime.now(timezone.utc)
    return jwt.encode({"sub": DEV_USER, "aud": AUDIENCE, "role": "developer",
                       "iat": now, "exp": now + timedelta(hours=8)}, _LAB_KEY, algorithm="HS256")


def require_developer(authorization: str | None = Header(default=None)) -> str:
    if not enabled():
        raise HTTPException(404, "Recurso indisponível.")
    if not isinstance(authorization, str) or not authorization.lower().startswith("bearer "):
        raise HTTPException(403, "Acesso restrito.")
    try:
        claims = jwt.decode(authorization.split(" ", 1)[1], _LAB_KEY,
                            algorithms=["HS256"], audience=AUDIENCE,
                            options={"require_exp": True, "require_aud": True, "require_sub": True})
        if claims.get("sub") != DEV_USER or claims.get("role") != "developer":
            raise ValueError("not developer")
    except Exception:
        raise HTTPException(403, "Acesso restrito.") from None
    return DEV_USER
