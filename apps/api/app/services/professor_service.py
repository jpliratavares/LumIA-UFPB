"""Serviço de identificação de professores e matérias que ministram."""
import json
import logging
from pathlib import Path
from typing import List

from app.config import ADMIN_USER, DATA_DIR, PROFESSOR_DEV_IDS
from app.services.rbac_service import is_master_admin
from app.services.subject_service import find_matching_subject, get_user_role, list_subject_ids

logger = logging.getLogger(__name__)

_PROFESSOR_SUBJECTS_CACHE: dict[str, List[str]] = {}
_PROFESSOR_JSON_PATH = DATA_DIR / "professor_subjects.json"


def _list_subjects_from_user_dir(user_id: str) -> List[str]:
    """Fallback local: matérias já sincronizadas em data/<user_id>."""
    base = DATA_DIR / user_id
    if not base.exists() or not base.is_dir():
        return []

    ignore = {"_debug"}
    subjects: list[str] = []
    for child in base.iterdir():
        if not child.is_dir():
            continue
        name = child.name.strip()
        if not name or name.lower() in ignore:
            continue
        subjects.append(name)

    # Remove duplicatas preservando ordem e normaliza espaços para compatibilidade.
    deduped: list[str] = []
    seen: set[str] = set()
    for name in subjects:
        normalized = name.replace(" ", "_")
        key = normalized.lower()
        if key in seen:
            continue
        seen.add(key)
        deduped.append(normalized)
    return deduped


def _load_professor_subjects() -> dict[str, List[str]]:
    """Carrega mapeamento professor -> matérias do arquivo JSON."""
    global _PROFESSOR_SUBJECTS_CACHE
    if _PROFESSOR_SUBJECTS_CACHE:
        return _PROFESSOR_SUBJECTS_CACHE
    if _PROFESSOR_JSON_PATH.exists():
        try:
            with open(_PROFESSOR_JSON_PATH, encoding="utf-8") as f:
                data = json.load(f)
            _PROFESSOR_SUBJECTS_CACHE = {k.lower(): v for k, v in data.items()}
        except Exception as e:
            logger.warning("Falha ao carregar professor_subjects.json: %s", e)
    return _PROFESSOR_SUBJECTS_CACHE


def is_platform_admin(user_id: str) -> bool:
    return is_master_admin(user_id)


def is_professor_of(user_id: str, subject: str | None = None) -> bool:
    """
    Verifica se o usuário é professor (com acesso a analytics/upload de conteúdo).
    Se subject for informado, verifica se ministra essa matéria.
    """
    uid = (user_id or "").lower().strip()
    if not uid:
        return False

    if is_master_admin(uid):
        return True

    if uid in PROFESSOR_DEV_IDS:
        return True

    subjects = get_professor_subjects(uid)
    if not subjects:
        return False
    if subject is None:
        return True

    matched = find_matching_subject(subject, subjects)
    return matched is not None


def get_professor_subjects(user_id: str) -> List[str]:
    """Retorna a lista de matérias que o professor ministra."""
    uid = (user_id or "").lower().strip()
    if uid in PROFESSOR_DEV_IDS:
        return []

    mapping = _load_professor_subjects()
    mapped = mapping.get(uid, [])
    if mapped:
        return mapped

    if get_user_role(uid) == "teacher":
        return list_subject_ids(uid)

    return _list_subjects_from_user_dir(uid)
