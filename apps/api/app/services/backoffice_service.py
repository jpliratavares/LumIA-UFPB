"""Serviço de backoffice: métricas gerais do LumIA."""
import logging
from pathlib import Path
from typing import Any, Dict, List

from app.config import DATA_DIR, INDEX_DIR, SHARED_DIR_NAME
from app.services.token_service import get_all_limits
from app.services.questions_service import get_subjects_with_questions

logger = logging.getLogger(__name__)

SUPPORTED_EXTENSIONS = {".pdf", ".txt", ".md"}


def _count_documents_in_dir(base: Path) -> Dict[str, int]:
    """Conta documentos por matéria em um diretório base (shared ou user)."""
    result: Dict[str, int] = {}
    if not base.exists() or not base.is_dir():
        return result
    for subj_dir in base.iterdir():
        if subj_dir.is_dir() and not subj_dir.name.startswith("_"):
            count = sum(
                1 for p in subj_dir.rglob("*")
                if p.is_file() and p.suffix.lower() in SUPPORTED_EXTENSIONS
            )
            if count > 0:
                result[subj_dir.name] = result.get(subj_dir.name, 0) + count
    return result


def _count_chunks_in_index(index_path: Path) -> int:
    """Conta chunks em índice FAISS ou lazy."""
    import pickle
    for fname in ("chunks.pkl", "lazy_chunks.pkl"):
        p = index_path / fname
        if p.exists():
            try:
                with open(p, "rb") as f:
                    chunks = pickle.load(f)
                return len(chunks) if isinstance(chunks, list) else 0
            except Exception as e:
                logger.warning("Erro ao ler %s: %s", p, e)
    return 0


def _get_chromadb_stats() -> Dict[str, Any]:
    """Retorna estatísticas do ChromaDB (coleções RAG e questions)."""
    try:
        from app.config import CHROMA_HOST, CHROMA_PORT, CHROMA_PERSIST_PATH
        import chromadb

        if CHROMA_HOST:
            client = chromadb.HttpClient(host=CHROMA_HOST, port=CHROMA_PORT)
        else:
            Path(CHROMA_PERSIST_PATH).mkdir(parents=True, exist_ok=True)
            client = chromadb.PersistentClient(path=CHROMA_PERSIST_PATH)

        collections = client.list_collections()
        total_chunks = 0
        rag_collections: List[Dict[str, Any]] = []

        questions_count = 0
        for coll in collections:
            n = coll.count()
            if coll.name == "lumia_questions":
                questions_count = n
            elif coll.name.startswith("rag_"):
                total_chunks += n
                rag_collections.append({"name": coll.name, "chunks": n})

        return {
            "collections_count": len(collections),
            "questions_count": questions_count,
            "rag_collections": rag_collections,
            "total_chunks": total_chunks,
        }
    except Exception as e:
        logger.warning("ChromaDB indisponível para backoffice: %s", e)
        return {
            "collections_count": 0,
            "questions_count": 0,
            "rag_collections": [],
            "total_chunks": 0,
            "error": str(e),
        }


def get_backoffice_stats() -> Dict[str, Any]:
    """
    Retorna métricas gerais do LumIA.
    - Documentos por matéria (shared + users)
    - Chunks indexados (FAISS ou ChromaDB)
    - Usuários
    - Perguntas registradas
    - Uso de tokens
    """
    shared_dir = DATA_DIR / SHARED_DIR_NAME
    index_shared = INDEX_DIR / "shared"
    index_user = INDEX_DIR / "user"

    # Documentos em shared
    shared_docs = _count_documents_in_dir(shared_dir)
    total_shared_docs = sum(shared_docs.values())

    # Documentos por usuário
    users: List[str] = []
    user_docs: Dict[str, Dict[str, int]] = {}
    total_user_docs = 0
    if DATA_DIR.exists():
        for d in DATA_DIR.iterdir():
            if d.is_dir() and not d.name.startswith("_") and d.name != SHARED_DIR_NAME:
                users.append(d.name)
                ud = _count_documents_in_dir(d)
                user_docs[d.name] = ud
                total_user_docs += sum(ud.values())

    # Chunks em índices FAISS (quando não usa ChromaDB)
    shared_chunks: Dict[str, int] = {}
    if index_shared.exists():
        for subj_dir in index_shared.iterdir():
            if subj_dir.is_dir():
                shared_chunks[subj_dir.name] = _count_chunks_in_index(subj_dir)
    total_faiss_chunks = sum(shared_chunks.values())
    user_chunks_total = 0
    if index_user.exists():
        for uid_dir in index_user.iterdir():
            if uid_dir.is_dir():
                for subj_dir in uid_dir.iterdir():
                    if subj_dir.is_dir():
                        user_chunks_total += _count_chunks_in_index(subj_dir)

    # ChromaDB
    chroma = _get_chromadb_stats()
    total_chroma_chunks = chroma.get("total_chunks", 0)
    questions_count = chroma.get("questions_count", 0)

    # Tokens
    limits = get_all_limits()
    token_usage = sum(d.get("usage_today", 0) for d in limits.values())
    total_users_with_limits = len(limits)

    # Matérias com perguntas
    try:
        subjects_with_questions = get_subjects_with_questions()
    except Exception as e:
        logger.warning("Erro ao listar matérias com perguntas: %s", e)
        subjects_with_questions = []

    return {
        "documents": {
            "shared": {
                "total": total_shared_docs,
                "by_subject": shared_docs,
            },
            "users": {
                "total": total_user_docs,
                "by_user": {u: sum(d.values()) for u, d in user_docs.items()},
                "by_subject": _merge_subject_counts(user_docs),
            },
            "total": total_shared_docs + total_user_docs,
        },
        "indexing": {
            "faiss_chunks_shared": sum(shared_chunks.values()),
            "faiss_chunks_users": user_chunks_total,
            "chromadb_chunks": total_chroma_chunks,
            "chromadb_collections": chroma.get("rag_collections", []),
            "total_chunks": total_faiss_chunks + user_chunks_total + total_chroma_chunks,
        },
        "users": {
            "count": len(users),
            "list": users[:50],
            "with_token_limits": total_users_with_limits,
        },
        "questions": {
            "total": questions_count,
            "subjects_with_questions": len(subjects_with_questions),
        },
        "token_usage": {
            "total_today": token_usage,
            "users_tracked": total_users_with_limits,
        },
    }


def _merge_subject_counts(user_docs: Dict[str, Dict[str, int]]) -> Dict[str, int]:
    """Agrega contagem de documentos por matéria entre usuários."""
    merged: Dict[str, int] = {}
    for ud in user_docs.values():
        for subj, count in ud.items():
            merged[subj] = merged.get(subj, 0) + count
    return merged
