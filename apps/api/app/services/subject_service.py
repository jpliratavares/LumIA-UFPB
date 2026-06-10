"""Normalização e correspondência de nomes de matérias (SIGAA aluno/docente)."""
import json
import re
from pathlib import Path
from typing import Any

from app.config import DATA_DIR
from app.services.rbac_service import is_master_admin

_COURSE_CODE_RE = re.compile(r"^(\d{7,8})")
_TURMA_RE = re.compile(r"^T\d+$", re.I)
_SPLIT_RE = re.compile(r"\s*[-–—]\s*")
_COM_SPLIT_RE = re.compile(r"\s+COM\s+", re.I)
_PROFILE_FILENAME = "_profile.json"


def normalize_subject_for_folder(name: str) -> str:
    """Normaliza nome para pastas (ex.: CALCULO I -> CALCULO_I)."""
    return (name or "").replace(" ", "_").strip("_")


def normalize_sigaa_course_title(title: str) -> str:
    cleaned = re.sub(r"\s*[-–—]\s*\d{4}\.\d\b", "", title or "")
    cleaned = re.sub(r"\b\d{4}\.\d\s*[-–—]\s*", "", cleaned)
    cleaned = re.sub(r"\s*\(\s*\d{4}\.\d\s*\)\s*", " ", cleaned)
    return re.sub(r"\s+", " ", cleaned).strip()


def extract_course_code(title: str) -> str | None:
    compact = (title or "").replace("_", " ").strip()
    match = _COURSE_CODE_RE.match(compact)
    return match.group(1) if match else None


def _strip_course_code(title: str) -> str:
    code = extract_course_code(title)
    if not code:
        return title
    return re.sub(rf"^{code}\s*[-–—]?\s*", "", title, flags=re.I).strip()


def _strip_professor_prefix(title: str) -> str:
    parts = _COM_SPLIT_RE.split(title, maxsplit=1)
    if len(parts) == 2 and len(parts[0].split()) <= 2:
        return parts[1].strip()
    return title


def _is_turma(part: str) -> bool:
    return bool(_TURMA_RE.match(part.strip()))


def extract_discipline_name(title: str) -> str:
    """Extrai o nome da disciplina, removendo código, docente e turma."""
    cleaned = normalize_sigaa_course_title((title or "").replace("_", " "))
    cleaned = _strip_course_code(cleaned)
    cleaned = _strip_professor_prefix(cleaned)

    parts = [part.strip() for part in _SPLIT_RE.split(cleaned) if part.strip()]
    parts = [part for part in parts if not _is_turma(part) and not part.isdigit()]

    if not parts:
        return cleaned.upper() or (title or "").replace("_", " ").strip().upper()

    # Prefere o trecho mais descritivo (ex.: "MODELAGEM DE DADOS" vs "DORGIVAL").
    discipline = max(parts, key=lambda part: (len(part.split()), len(part)))
    return re.sub(r"\s+", " ", discipline).strip().upper()


def canonical_subject_key(title: str) -> str:
    """Chave estável para pastas/API (ex.: 8103151_MODELAGEM_DE_DADOS)."""
    code = extract_course_code(title)
    discipline = extract_discipline_name(title)
    slug = normalize_subject_for_folder(discipline)
    if code:
        return f"{code}_{slug}"
    return slug


def subject_keys_match(left: str, right: str) -> bool:
    return canonical_subject_key(left) == canonical_subject_key(right)


def find_matching_subject(requested: str, available: list[str]) -> str | None:
    if not requested or not available:
        return None
    if requested in available:
        return requested

    requested_key = canonical_subject_key(requested)
    for subject in available:
        if subject_keys_match(subject, requested):
            return subject

    requested_norm = normalize_subject_for_folder(requested).lower()
    for subject in available:
        if normalize_subject_for_folder(subject).lower() == requested_norm:
            return subject

    return None


def build_subject_record(raw_title: str) -> dict[str, str]:
    subject_id = canonical_subject_key(raw_title)
    return {
        "id": subject_id,
        "name": extract_discipline_name(raw_title),
        "raw": raw_title.strip(),
    }


def save_user_profile(
    user_id: str,
    role: str,
    user_name: str | None = None,
    portal_type: str | None = None,
) -> None:
    """Persiste cargo SIGAA (role) e portal usado no login (portal_type)."""
    user_dir = DATA_DIR / user_id
    user_dir.mkdir(parents=True, exist_ok=True)
    sigaa_role = role if role in {"student", "teacher"} else "student"
    if portal_type in {"student", "teacher"}:
        portal = portal_type
    else:
        portal = sigaa_role
    payload: dict[str, Any] = {
        "role": sigaa_role,
        "portal_type": portal,
    }
    if user_name:
        payload["user_name"] = user_name
    (user_dir / _PROFILE_FILENAME).write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def get_user_role(user_id: str) -> str:
    """Cargo exibido na UI: sempre o vínculo SIGAA salvo no perfil (_profile.json)."""
    profile_path = DATA_DIR / user_id / _PROFILE_FILENAME
    if profile_path.exists():
        try:
            data = json.loads(profile_path.read_text(encoding="utf-8"))
            role = (data.get("role") or "student").lower()
            if role in {"student", "teacher"}:
                return role
        except (OSError, json.JSONDecodeError):
            pass
    return "student"


def get_user_portal_type(user_id: str) -> str:
    """Portal SIGAA usado no login/sync (discente ou docente)."""
    profile_path = DATA_DIR / user_id / _PROFILE_FILENAME
    if profile_path.exists():
        try:
            data = json.loads(profile_path.read_text(encoding="utf-8"))
            portal = (data.get("portal_type") or data.get("role") or "student").lower()
            if portal in {"student", "teacher"}:
                return portal
        except (OSError, json.JSONDecodeError):
            pass
    return "student"


def _parse_enrolled_subjects(data: Any) -> list[dict[str, str]]:
    if not isinstance(data, list):
        return []

    records: list[dict[str, str]] = []
    seen: set[str] = set()
    for item in data:
        if isinstance(item, str) and item.strip():
            record = build_subject_record(item)
        elif isinstance(item, dict):
            raw = (item.get("raw") or item.get("name") or item.get("id") or "").strip()
            if not raw:
                continue
            record = build_subject_record(raw)
            if item.get("id"):
                record["id"] = normalize_subject_for_folder(str(item["id"]))
            if item.get("name"):
                record["name"] = str(item["name"]).strip().upper()
        else:
            continue

        if record["id"] in seen:
            continue
        seen.add(record["id"])
        records.append(record)
    return records


def list_subject_records(user_id: str) -> list[dict[str, str]]:
    """Matérias atribuídas ao usuário com id canônico e nome unificado."""
    user_dir = DATA_DIR / user_id
    if not user_dir.exists():
        return []

    enrolled_path = user_dir / "_enrolled.json"
    if enrolled_path.exists():
        try:
            data = json.loads(enrolled_path.read_text(encoding="utf-8"))
            records = _parse_enrolled_subjects(data.get("subjects", []))
            return sorted(records, key=lambda item: item["name"])
        except (OSError, json.JSONDecodeError):
            pass

    # Discentes só veem matérias registradas no SIGAA (_enrolled.json).
    if get_user_role(user_id) == "student" and not is_master_admin(user_id):
        return []

    records = []
    seen: set[str] = set()
    for child in user_dir.iterdir():
        if not child.is_dir() or child.name.startswith("_"):
            continue
        record = build_subject_record(child.name)
        if record["id"] in seen:
            continue
        seen.add(record["id"])
        records.append(record)
    return sorted(records, key=lambda item: item["name"])


def list_subject_ids(user_id: str) -> list[str]:
    return [record["id"] for record in list_subject_records(user_id)]


def find_subject_dir(base_dir: Path, subject: str) -> Path | None:
    if not base_dir.exists() or not base_dir.is_dir():
        return None

    candidates = [
        subject,
        normalize_subject_for_folder(subject),
        subject.replace("_", " "),
        subject.replace(" ", "_"),
        canonical_subject_key(subject),
    ]
    seen: set[str] = set()
    for cand in candidates:
        if not cand or cand in seen:
            continue
        seen.add(cand)
        path = base_dir / cand
        if path.exists() and path.is_dir():
            return path

    target_key = canonical_subject_key(subject)
    for child in base_dir.iterdir():
        if not child.is_dir() or child.name.startswith("_"):
            continue
        if canonical_subject_key(child.name) == target_key:
            return child
    return None
