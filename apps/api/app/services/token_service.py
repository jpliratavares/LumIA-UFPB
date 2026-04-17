"""Serviço de limites de tokens com cache em memória e persistência periódica."""
import asyncio
import json
import logging
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, Tuple

from app.config import TOKEN_LIMITS_FILE

logger = logging.getLogger(__name__)

_cache: Dict[str, Dict[str, Any]] = {}
_dirty = False
_save_task: asyncio.Task | None = None


def _load_token_limits() -> Dict[str, Dict[str, Any]]:
    """Carrega limites do arquivo (uma vez no startup, depois usa cache)."""
    global _cache
    if TOKEN_LIMITS_FILE.exists():
        try:
            with open(TOKEN_LIMITS_FILE, "r", encoding="utf-8") as f:
                _cache = json.load(f)
        except Exception as e:
            logger.warning("Erro ao carregar token_limits: %s", e)
            _cache = {}
    else:
        _cache = {}
    return _cache


def _save_token_limits() -> None:
    """Persiste limites no disco."""
    global _dirty
    try:
        TOKEN_LIMITS_FILE.parent.mkdir(parents=True, exist_ok=True)
        TOKEN_LIMITS_FILE.write_text(
            json.dumps(_cache, indent=2),
            encoding="utf-8",
        )
        _dirty = False
    except Exception as e:
        logger.warning("Erro ao salvar token_limits: %s", e)


def _mark_dirty() -> None:
    global _dirty
    _dirty = True


async def _periodic_save() -> None:
    """Salva a cada 10 segundos se houver alterações."""
    while True:
        await asyncio.sleep(10)
        if _dirty:
            _save_token_limits()


def get_user_daily_limit(user_id: str) -> int:
    limits = _cache if _cache else _load_token_limits()
    return limits.get(user_id, {}).get("daily_limit", 100)


def get_user_usage_today(user_id: str) -> int:
    limits = _cache if _cache else _load_token_limits()
    user_data = limits.get(user_id, {})

    today = datetime.now().strftime("%Y-%m-%d")
    if user_data.get("last_reset_date") != today:
        user_data = dict(user_data)
        user_data["last_reset_date"] = today
        user_data["usage_today"] = 0
        limits[user_id] = user_data
        _mark_dirty()
        _save_token_limits()

    return user_data.get("usage_today", 0)


def increment_user_usage(user_id: str) -> None:
    limits = _cache if _cache else _load_token_limits()
    user_data = dict(limits.get(user_id, {}))

    if "daily_limit" not in user_data:
        user_data["daily_limit"] = 100

    today = datetime.now().strftime("%Y-%m-%d")
    if user_data.get("last_reset_date") != today:
        user_data["last_reset_date"] = today
        user_data["usage_today"] = 0

    user_data["usage_today"] = user_data.get("usage_today", 0) + 1
    limits[user_id] = user_data
    _mark_dirty()
    _save_token_limits()


def set_user_daily_limit(user_id: str, limit: int) -> None:
    limits = _cache if _cache else _load_token_limits()
    if user_id not in limits:
        limits[user_id] = {}
    limits[user_id]["daily_limit"] = limit
    _mark_dirty()
    _save_token_limits()


def _seconds_until_midnight() -> int:
    """Segundos até a próxima meia-noite (corrigido para fins de mês)."""
    now = datetime.now()
    tomorrow = now + timedelta(days=1)
    midnight = tomorrow.replace(hour=0, minute=0, second=0, microsecond=0)
    return int((midnight - now).total_seconds())


def check_token_limit(user_id: str) -> Tuple[bool, str]:
    """Retorna (pode_enviar, mensagem_descriptiva)."""
    daily_limit = get_user_daily_limit(user_id)
    usage_today = get_user_usage_today(user_id)

    if usage_today >= daily_limit:
        remaining_seconds = _seconds_until_midnight()
        return (
            False,
            f"Limite diario atingido! Voce usou {usage_today}/{daily_limit} perguntas. "
            f"Tente novamente amanha (em ~{remaining_seconds // 3600}h).",
        )

    return True, f"Perguntas: {usage_today + 1}/{daily_limit}"


def reset_user_usage(user_id: str) -> None:
    limits = _cache if _cache else _load_token_limits()
    if user_id not in limits:
        limits[user_id] = {}
    limits[user_id]["usage_today"] = 0
    limits[user_id]["last_reset_date"] = datetime.now().strftime("%Y-%m-%d")
    _mark_dirty()
    _save_token_limits()


def get_all_limits() -> Dict[str, Dict[str, Any]]:
    return _cache if _cache else _load_token_limits()
