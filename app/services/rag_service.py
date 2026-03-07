"""Serviço RAG: stores compartilhados + por usuário, com persistência."""
import logging
import shutil
from pathlib import Path
from typing import Dict, List, Tuple

from app.config import (
    CHUNK_OVERLAP,
    CHUNK_SIZE,
    DATA_DIR,
    EMBEDDING_MODEL,
    INDEX_DIR,
    LAZY_INDEX_THRESHOLD,
    MIN_SCORE_THRESHOLD,
    SHARED_DIR_NAME,
    TOP_K,
    TOP_K_FINAL,
)
from app.core.chunking import chunk_documents
from app.core.document_loader import load_documents
from app.core.vectorstore import LazyVectorStore, VectorStore

logger = logging.getLogger(__name__)

# Store compartilhado por matéria (evita duplicação entre usuários)
_shared_stores: Dict[str, VectorStore | LazyVectorStore] = {}
# Store por usuário (documentos pessoais)
_user_stores: Dict[str, Dict[str, VectorStore | LazyVectorStore]] = {}
# Metadados
_store_meta: Dict[str, Dict[str, Dict[str, int]]] = {}
# Chats em memória (por usuário)
_chats: Dict[str, Dict[str, Dict[str, List[Dict[str, str]]]]] = {}


def _index_path(scope: str, subject: str, user_id: str | None = None) -> Path:
    """Caminho para persistir índice."""
    if scope == "shared":
        return INDEX_DIR / "shared" / subject
    return INDEX_DIR / "user" / user_id / subject


def _resolve_shared_dir(subject: str) -> Path | None:
    """Resolve o diretório shared para a matéria, tentando variações (CALCULO_I vs CALCULO I)."""
    shared_base = DATA_DIR / SHARED_DIR_NAME
    candidates = [subject, subject.replace("_", " "), subject.replace(" ", "_")]
    for cand in candidates:
        path = shared_base / cand
        if path.exists() and path.is_dir():
            return path
    return None


def _get_shared_store(subject: str) -> Tuple[VectorStore, Dict[str, int]]:
    """Retorna store compartilhado para a matéria (documentos em data/shared/<subject>/)."""
    if subject in _shared_stores:
        return _shared_stores[subject], _store_meta.setdefault("shared", {}).get(subject, {})

    shared_dir = _resolve_shared_dir(subject)
    docs = []
    if shared_dir is not None:
        logger.info("RAG: carregando shared/%s...", subject)
        docs = load_documents(shared_dir, subject, include_shared=False, base_dir=DATA_DIR)

    index_path = _index_path("shared", subject)
    chunks_preview = chunk_documents(docs, CHUNK_SIZE, CHUNK_OVERLAP) if docs else []
    use_lazy = len(chunks_preview) > LAZY_INDEX_THRESHOLD

    store: VectorStore | LazyVectorStore = (
        LazyVectorStore(EMBEDDING_MODEL, CHUNK_SIZE, CHUNK_OVERLAP)
        if use_lazy
        else VectorStore(EMBEDDING_MODEL, CHUNK_SIZE, CHUNK_OVERLAP)
    )
    loaded = store.load(index_path)
    min_chunks_expected = max(1, len(docs) * 2)
    if loaded and docs and len(store.chunks) < min_chunks_expected:
        logger.info("Índice shared/%s desatualizado (%d chunks para %d docs), reindexando", subject, len(store.chunks), len(docs))
        loaded = False
    if not loaded or not docs:
        mode = "lazy (BM25 sob demanda)" if use_lazy else "FAISS"
        logger.info("Indexando shared/%s: %d docs -> %s (%d chunks)", subject, len(docs), mode, len(chunks_preview))
        store.build(docs)
        if docs:
            store.save(index_path)
    elif docs:
        logger.info("Índice shared/%s carregado do cache: %d chunks", subject, len(store.chunks))

    meta = {"docs": len(docs), "chunks": len(store.chunks)}
    _shared_stores[subject] = store
    _store_meta.setdefault("shared", {})[subject] = meta
    return store, meta


def _get_user_store(user_id: str, subject: str) -> Tuple[VectorStore, Dict[str, int]]:
    """Retorna store do usuário (data/<user_id>/<subject>/)."""
    user_stores = _user_stores.setdefault(user_id, {})
    user_metas = _store_meta.setdefault(user_id, {})

    if subject in user_stores:
        return user_stores[subject], user_metas.get(subject, {})

    subject_dir = DATA_DIR / user_id / subject
    if not subject_dir.exists() or not subject_dir.is_dir():
        raise FileNotFoundError(f"Materia não encontrada: {subject}")

    logger.info("RAG: carregando documentos de %s/%s...", user_id, subject)
    docs = load_documents(subject_dir, subject, include_shared=True, base_dir=DATA_DIR)
    index_path = _index_path("user", subject, user_id)
    chunks_preview = chunk_documents(docs, CHUNK_SIZE, CHUNK_OVERLAP) if docs else []
    use_lazy = len(chunks_preview) > LAZY_INDEX_THRESHOLD

    store = (
        LazyVectorStore(EMBEDDING_MODEL, CHUNK_SIZE, CHUNK_OVERLAP)
        if use_lazy
        else VectorStore(EMBEDDING_MODEL, CHUNK_SIZE, CHUNK_OVERLAP)
    )
    loaded = store.load(index_path)
    min_chunks_expected = max(1, len(docs) * 2)
    if loaded and docs and len(store.chunks) < min_chunks_expected:
        logger.info("Índice user %s/%s desatualizado (%d chunks para %d docs), reindexando", user_id, subject, len(store.chunks), len(docs))
        loaded = False
    if not loaded or not docs:
        mode = "lazy (BM25 sob demanda)" if use_lazy else "FAISS"
        logger.info("Indexando user %s/%s: %d docs -> %s (%d chunks)", user_id, subject, len(docs), mode, len(chunks_preview))
        store.build(docs)
        if docs:
            store.save(index_path)
    elif docs:
        logger.info("Índice %s/%s carregado do cache: %d chunks", user_id, subject, len(store.chunks))

    meta = {"docs": len(docs), "chunks": len(store.chunks)}
    user_stores[subject] = store
    user_metas[subject] = meta
    return store, meta


def ensure_store(user_id: str, subject: str) -> Tuple[VectorStore, Dict[str, int]]:
    """
    Garante que existe store para user+subject.
    Usa o store com mais chunks para evitar índice desatualizado (stale cache).
    """
    shared_store, shared_meta = _get_shared_store(subject)
    user_store, user_meta = _get_user_store(user_id, subject)
    shared_chunks = shared_meta.get("chunks", 0)
    user_chunks = user_meta.get("chunks", 0)

    if user_chunks == 0:
        return shared_store, shared_meta
    # Preferir store com mais chunks (evita índice desatualizado do usuário)
    if shared_chunks > user_chunks:
        logger.info("Usando shared (%d chunks) em vez de user (%d chunks)", shared_chunks, user_chunks)
        return shared_store, shared_meta
    return user_store, user_meta


def search(user_id: str, subject: str, query: str) -> List[Dict[str, str]]:
    """Busca no RAG com score threshold."""
    store, _ = ensure_store(user_id, subject)
    hits = store.search(query, top_k=TOP_K, min_score=MIN_SCORE_THRESHOLD)
    return hits[:TOP_K_FINAL]


def invalidate_shared(subject: str) -> None:
    """Invalida cache compartilhado após upload e remove índice em disco para forçar reindexação."""
    _shared_stores.pop(subject, None)
    _store_meta.get("shared", {}).pop(subject, None)
    for uid in list(_user_stores.keys()):
        _user_stores[uid].pop(subject, None)
        _store_meta.get(uid, {}).pop(subject, None)
    # Remove índice shared em disco para que a próxima requisição reconstrua com os novos documentos
    shared_index = _index_path("shared", subject)
    if shared_index.exists():
        try:
            shutil.rmtree(shared_index)
            logger.info("Índice shared removido para reindexação: %s", shared_index)
        except OSError as e:
            logger.warning("Não foi possível remover índice em %s: %s", shared_index, e)
    # Remove índices de usuário (incluem shared) para forçar reindexação
    user_index_base = INDEX_DIR / "user"
    if user_index_base.exists():
        for uid_dir in user_index_base.iterdir():
            if uid_dir.is_dir():
                user_subj_index = uid_dir / subject
                if user_subj_index.exists():
                    try:
                        shutil.rmtree(user_subj_index)
                        logger.info("Índice user %s/%s removido para reindexação", uid_dir.name, subject)
                    except OSError as e:
                        logger.warning("Não foi possível remover índice em %s: %s", user_subj_index, e)
    logger.info("Cache invalidado para matéria: %s", subject)


def invalidate_user(user_id: str, subject: str | None = None) -> None:
    """Invalida cache do usuário."""
    if subject:
        _user_stores.get(user_id, {}).pop(subject, None)
        _store_meta.get(user_id, {}).pop(subject, None)
    else:
        _user_stores.pop(user_id, None)
        _store_meta.pop(user_id, None)
        _chats.pop(user_id, None)


def get_chats(user_id: str) -> Dict[str, Dict[str, List[Dict[str, str]]]]:
    return _chats.setdefault(user_id, {})


def set_chat(user_id: str, chat_id: str, subject: str, messages: List[Dict[str, str]]) -> None:
    _chats.setdefault(user_id, {})[chat_id] = {"subject": subject, "messages": messages}


def get_chat(user_id: str, chat_id: str) -> Dict | None:
    return _chats.get(user_id, {}).get(chat_id)


def list_subjects(user_id: str) -> List[str]:
    user_dir = DATA_DIR / user_id
    if not user_dir.exists():
        return []
    return sorted([p.name for p in user_dir.iterdir() if p.is_dir() and not p.name.startswith("_")])
