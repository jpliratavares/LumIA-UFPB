"""Modo de teste: restringe matérias visíveis para admins master (ex.: joao.tavares)."""
import json
import logging
from pathlib import Path
from typing import Any

from app.config import DATA_DIR
from app.services.rbac_service import is_master_admin
from app.services.subject_service import build_subject_record, find_matching_subject

logger = logging.getLogger(__name__)

_TEST_MODE_FILENAME = "_test_mode.json"


def can_use_test_mode(user_id: str) -> bool:
    return is_master_admin(user_id)


def _test_mode_path(user_id: str) -> Path:
    return DATA_DIR / user_id / _TEST_MODE_FILENAME


def get_test_mode(user_id: str) -> dict[str, Any]:
    default: dict[str, Any] = {
        "enabled": False,
        "subject_id": None,
        "subject_name": None,
    }
    if not can_use_test_mode(user_id):
        return default

    path = _test_mode_path(user_id)
    if not path.exists():
        return default

    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("Falha ao ler modo de teste de %s: %s", user_id, exc)
        return default

    return {
        "enabled": bool(data.get("enabled")),
        "subject_id": data.get("subject_id") or None,
        "subject_name": data.get("subject_name") or None,
    }


def set_test_mode(
    user_id: str,
    enabled: bool,
    subject_id: str | None = None,
    subject_name: str | None = None,
) -> dict[str, Any]:
    if not can_use_test_mode(user_id):
        raise PermissionError("Modo de teste não disponível para este usuário.")

    user_dir = DATA_DIR / user_id
    user_dir.mkdir(parents=True, exist_ok=True)

    payload = {
        "enabled": enabled,
        "subject_id": subject_id if enabled else None,
        "subject_name": subject_name if enabled else None,
    }
    _test_mode_path(user_id).write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return payload


def list_all_system_subject_records(all_names: list[str]) -> list[dict[str, str]]:
    seen: set[str] = set()
    records: list[dict[str, str]] = []
    for name in all_names:
        record = build_subject_record(name)
        if record["id"] in seen:
            continue
        seen.add(record["id"])
        records.append(record)
    return sorted(records, key=lambda item: item["name"])


def apply_test_mode_filter(user_id: str, records: list[dict[str, str]]) -> list[dict[str, str]]:
    state = get_test_mode(user_id)
    if not state.get("enabled") or not state.get("subject_id"):
        return records

    target_id = state["subject_id"]
    available_ids = [record["id"] for record in records]
    matched_id = find_matching_subject(target_id, available_ids)
    if not matched_id:
        return []

    return [record for record in records if record["id"] == matched_id]


def apply_test_mode_filter_ids(user_id: str, subject_ids: list[str]) -> list[str]:
    state = get_test_mode(user_id)
    if not state.get("enabled") or not state.get("subject_id"):
        return subject_ids

    matched = find_matching_subject(state["subject_id"], subject_ids)
    return [matched] if matched else []
