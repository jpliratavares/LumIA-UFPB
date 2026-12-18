"""Serviço de listagem de materiais por matéria (shared + usuário)."""
import uuid
import hashlib
from pathlib import Path

from app.config import DATA_DIR, SHARED_DIR_NAME
from app.services.subject_aliases import SubjectAliases, folder_name, safe_subject_name

SUPPORTED_EXTENSIONS = {".pdf", ".txt", ".text", ".md", ".markdown", ".html", ".htm", ".docx", ".rtf"}


def shared_corpus_files(data_dir: Path) -> dict[str, set[str]]:
    """Discover nonempty shared course material files and their exact RAG source IDs.

    Do not enumerate individual folders, accept symlinks, or surface generated
    SIGAA debug/placeholder files. Discovery does not parse documents or embed them.
    """
    root = data_dir / SHARED_DIR_NAME
    if not root.is_dir() or root.is_symlink():
        return {}
    result = {}
    for directory in sorted(root.iterdir()):
        if not safe_subject_name(directory.name) or directory.is_symlink() or not directory.is_dir():
            continue
        sources = set()
        for path in directory.rglob("*"):
            relative = path.relative_to(directory)
            if any(part.startswith(("_", ".")) or part.casefold().startswith(("debug_", "debug-"))
                   or part.casefold() == "debug" for part in relative.parts):
                continue
            if path.suffix.lower() not in SUPPORTED_EXTENSIONS or not path.is_file() or path.is_symlink():
                continue
            try:
                if (not path.resolve().is_relative_to(directory.resolve()) or
                        any(parent.is_symlink() for parent in path.parents if parent != root and parent.is_relative_to(directory))
                        or path.stat().st_size == 0):
                    continue
            except OSError:
                continue
            sources.add(f"{directory.name}/{relative.as_posix()}")
        if sources:
            result[directory.name] = sources
    return result


def _normalize_subject_for_folder(name: str) -> str:
    """Normaliza nome para corresponder às pastas (ex: CALCULO I -> CALCULO_I)."""
    return folder_name(name)


def list_subject_files(user_id: str, subject: str) -> list[dict]:
    """
    Lista arquivos de uma matéria: shared + pasta do usuário.
    Retorna lista de dicts com id, nome, tipo, compartilhado.
    """
    subject_norm = _normalize_subject_for_folder(subject)
    # Use the same catalog as RAG. The import is local to avoid a module cycle.
    from app.services.rag_service import get_all_subjects_in_system
    aliases = SubjectAliases([subject, *get_all_subjects_in_system()])
    candidates = aliases.aliases(subject)
    # Preserve direct space/underscore variants for callers and tests.
    candidates = list(dict.fromkeys([*candidates, subject_norm, subject_norm.replace("_", " "), subject]))

    files: list[dict] = []
    paths_by_name: dict[str, list[Path]] = {}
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
                # Identical names may represent distinct materials in the old/new folders.
                prior = paths_by_name.setdefault(name, [])
                duplicate = False
                for existing in prior:
                    try:
                        if existing.resolve() == path.resolve():
                            duplicate = True
                        elif existing.stat().st_size == path.stat().st_size:
                            with existing.open("rb") as left, path.open("rb") as right:
                                duplicate = hashlib.file_digest(left, "sha256").digest() == hashlib.file_digest(right, "sha256").digest()
                    except OSError:
                        pass
                    if duplicate:
                        break
                if duplicate:
                    continue
                prior.append(path)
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
