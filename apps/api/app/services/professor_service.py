"""Serviço de identificação de professores e matérias que ministram."""
import json
import logging
from pathlib import Path
from typing import List

from app.config import ADMIN_USER, DATA_DIR, PROFESSOR_DEV_IDS

logger = logging.getLogger(__name__)

_PROFESSOR_SUBJECTS_CACHE: dict[str, List[str]] = {}
_PROFESSOR_JSON_PATH = DATA_DIR / "professor_subjects.json"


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


def is_professor_of(user_id: str, subject: str | None = None) -> bool:
    """
    Verifica se o usuário é professor (com acesso a analytics).
    Se subject for informado, verifica se ministra essa matéria.
    Considera: admin, PROFESSOR_DEV_IDS (dev) e professor_subjects.json.
    """
    uid = (user_id or "").lower().strip()
    if not uid:
        return False

    # Admin tem acesso total
    if uid == (ADMIN_USER or "").lower():
        return True

    # Professores em desenvolvimento veem todas as matérias
    if uid in PROFESSOR_DEV_IDS:
        return True

    # Cadastro externo
    mapping = _load_professor_subjects()
    if uid not in mapping:
        return False
    subjects = mapping[uid]
    if subject is None:
        return True
    subj_norm = (subject or "").replace(" ", "_").strip()
    return any(
        s.replace(" ", "_").lower() == subj_norm.lower()
        for s in subjects
    )


def get_professor_subjects(user_id: str) -> List[str]:
    """Retorna a lista de matérias que o professor ministra."""
    uid = (user_id or "").lower().strip()
    if uid in PROFESSOR_DEV_IDS:
        # Em dev: retorna todas as matérias com perguntas (via analytics)
        return []  # Lista vazia = todas (tratado no analytics)
    mapping = _load_professor_subjects()
    return mapping.get(uid, [])
