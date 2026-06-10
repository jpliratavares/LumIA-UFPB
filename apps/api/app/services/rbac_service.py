"""Controle de acesso (RBAC) centralizado."""
from app.config import ADMIN_UPLOADERS, ADMIN_USER, ENABLE_MASTER_ADMIN, MASTER_ADMIN_IDS


def is_master_admin(user_id: str) -> bool:
    """
    Admin master da plataforma: backoffice, tokens, todas matérias, modo de teste.
    Desabilitado por padrão (ENABLE_MASTER_ADMIN=false).
    """
    if not ENABLE_MASTER_ADMIN:
        return False
    uid = (user_id or "").lower().strip()
    if not uid:
        return False
    if uid == (ADMIN_USER or "").lower():
        return True
    if uid in [u.lower() for u in MASTER_ADMIN_IDS]:
        return True
    return False


def is_content_uploader(user_id: str) -> bool:
    """Usuários autorizados a enviar conteúdo sem ser admin master."""
    uid = (user_id or "").lower().strip()
    return bool(uid) and uid in [u.lower() for u in ADMIN_UPLOADERS]


# Alias usado em rotas e testes existentes
is_platform_admin = is_master_admin
