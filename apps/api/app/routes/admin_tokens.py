"""Rotas de admin para limites de tokens."""
import logging

from fastapi import APIRouter, Depends

from app.schemas import SetTokenLimitRequest
from app.security import require_admin, validate_path_component
from app.services.token_service import (
    get_all_limits,
    get_user_daily_limit,
    get_user_usage_today,
    set_user_daily_limit,
    reset_user_usage,
)

logger = logging.getLogger(__name__)
router = APIRouter(
    prefix="/api/admin/users",
    tags=["admin-tokens"],
    dependencies=[Depends(require_admin)],
)


@router.get("/token-limits")
def list_all_user_limits():
    limits = get_all_limits()
    users = [
        {
            "user_id": uid,
            "daily_limit": d.get("daily_limit", 100),
            "usage_today": d.get("usage_today", 0),
            "last_reset_date": d.get("last_reset_date"),
        }
        for uid, d in limits.items()
    ]
    return {"users": users}


@router.get("/{user_id}/token-stats")
def get_user_token_stats(user_id: str):
    user_id = validate_path_component(user_id)
    return {
        "user_id": user_id,
        "daily_limit": get_user_daily_limit(user_id),
        "usage_today": get_user_usage_today(user_id),
        "last_reset_date": get_all_limits().get(user_id, {}).get("last_reset_date"),
    }


@router.post("/{user_id}/token-limit")
def set_user_token_limit(user_id: str, body: SetTokenLimitRequest):
    user_id = validate_path_component(user_id)
    set_user_daily_limit(user_id, body.daily_limit)
    return {
        "status": "ok",
        "user_id": user_id,
        "daily_limit": body.daily_limit,
        "message": f"Limite de {body.daily_limit} perguntas/dia definido",
    }


@router.post("/{user_id}/reset-usage")
def reset_user_usage_endpoint(user_id: str):
    user_id = validate_path_component(user_id)
    reset_user_usage(user_id)
    return {"status": "ok", "user_id": user_id, "message": "Uso resetado"}
