"""Serviço de identificação de professores e matérias que ministram."""
import json
import logging
from pathlib import Path
from typing import List

from app.config import ADMIN_USER, DATA_DIR, PROFESSOR_DEV_IDS
from app.services import learning_store
from app.services.subject_resolver import dedupe_subjects, same_subject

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


def _list_subjects_from_enrolled_json(user_id: str) -> List[str]:
    enrolled_path = DATA_DIR / user_id / "_enrolled.json"
    if not enrolled_path.exists():
        return []
    try:
        data = json.loads(enrolled_path.read_text(encoding="utf-8"))
    except Exception as exc:
        logger.warning("Falha ao carregar _enrolled.json de professor %s: %s", user_id, exc)
        return []
    subjects = data.get("subjects", [])
    if not isinstance(subjects, list):
        return []
    return [str(subject) for subject in subjects if str(subject).strip()]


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


def _has_trusted_persisted_teacher_role(user_id: str) -> bool:
    try:
        user = learning_store.get_student_by_user_id(user_id)
    except Exception:
        return False
    return bool(user and user.get("role") in {"teacher", "admin"})


def _can_use_local_subject_fallback(user_id: str, mapped_subjects: List[str]) -> bool:
    uid = user_id.lower()
    return bool(
        mapped_subjects
        or uid == (ADMIN_USER or "").lower()
        or uid in PROFESSOR_DEV_IDS
        or _has_trusted_persisted_teacher_role(uid)
    )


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

    # Cadastro externo com fallback para matérias sincronizadas no data/<user>.
    subjects = get_professor_subjects(uid)
    if not subjects:
        return False
    if subject is None:
        return True
    return any(same_subject(raw_subject, subject) for raw_subject in subjects)


def get_professor_subjects(user_id: str) -> List[str]:
    """Retorna a lista de matérias que o professor ministra."""
    uid = (user_id or "").lower().strip()
    if uid in PROFESSOR_DEV_IDS:
        # Em dev: retorna todas as matérias com perguntas (via analytics)
        return []  # Lista vazia = todas (tratado no analytics)

    mapping = _load_professor_subjects()
    mapped = mapping.get(uid, [])
    if mapped:
        return mapped

    if not _can_use_local_subject_fallback(uid, mapped):
        return []

    enrolled = _list_subjects_from_enrolled_json(uid)
    if enrolled:
        return enrolled

    return _list_subjects_from_user_dir(uid)


def get_professor_subject_refs(user_id: str) -> list[dict]:
    """Retorna materias do professor com chave canonica para analytics."""
    return [
        {
            "raw_subject": subject.raw_subject,
            "subject_key": subject.subject_key,
            "subject_ref": subject.subject_ref,
            "display_name": subject.display_name,
            "sigaa_code": subject.sigaa_code,
            "class_section": subject.class_section,
        }
        for subject in dedupe_subjects(get_professor_subjects(user_id))
    ]
