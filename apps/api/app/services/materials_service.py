"""Serviço de listagem de materiais por matéria (shared + usuário)."""
import uuid
from pathlib import Path

from app.config import DATA_DIR, SHARED_DIR_NAME

SUPPORTED_EXTENSIONS = {".pdf", ".txt", ".text", ".md", ".markdown", ".html", ".htm", ".docx", ".rtf"}


def _normalize_subject_for_folder(name: str) -> str:
    """Normaliza nome para corresponder às pastas (ex: CALCULO I -> CALCULO_I)."""
    return name.replace(" ", "_").strip("_")


def list_subject_files(user_id: str, subject: str) -> list[dict]:
    """
    Lista arquivos de uma matéria: shared + pasta do usuário.
    Retorna lista de dicts com id, nome, tipo, compartilhado.
    """
    subject_norm = _normalize_subject_for_folder(subject)
    candidates = [subject_norm, subject_norm.replace("_", " "), subject.replace(" ", "_")]

    files: list[dict] = []
    seen_names: set[str] = set()
    seen_dirs: set[str] = set()

    def add_from_dir(base_dir: Path, subject_folder: str) -> None:
        target = base_dir / subject_folder
        if not target.exists() or not target.is_dir():
            return
        if str(target) in seen_dirs:
            return
        seen_dirs.add(str(target))
        for path in sorted(target.glob("**/*")):
            if path.is_file() and path.suffix.lower() in SUPPORTED_EXTENSIONS:
                name = path.name
                if name in seen_names:
                    continue
                seen_names.add(name)
                ext = path.suffix.lower()
                tipo = ext[1:].upper() if len(ext) > 1 else "TXT"
                files.append({
                    "id": str(uuid.uuid4()),
                    "nome": name,
                    "tipo": tipo,
                    "url": str(path),
                    "course_id": f"local_{subject_norm.lower()}",
                    "course_name": subject_norm.replace("_", " "),
                    "compartilhado": base_dir.name == SHARED_DIR_NAME,
                })

    for cand in candidates:
        add_from_dir(DATA_DIR / SHARED_DIR_NAME, cand)
    for cand in candidates:
        add_from_dir(DATA_DIR / user_id, cand)

    return files
