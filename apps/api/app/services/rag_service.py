"""Serviço RAG: stores compartilhados + por usuário, com persistência."""
import json
import logging
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Tuple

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
    USE_CHROMADB,
)
from app.core.chunking import chunk_documents
from app.core.document_loader import load_documents, SUPPORTED_EXTENSIONS
from app.core.vectorstore import ChromaVectorStore, LazyVectorStore, VectorStore
from app.services.materials_service import _normalize_subject_for_folder
from app.services.subject_service import (
    canonical_subject_key,
    find_matching_subject,
    find_subject_dir,
    list_subject_ids,
    list_subject_records,
    subject_keys_match,
)

logger = logging.getLogger(__name__)

# Store compartilhado por matéria (evita duplicação entre usuários)
_shared_stores: Dict[str, VectorStore | LazyVectorStore | ChromaVectorStore] = {}
# Store por usuário (documentos pessoais)
_user_stores: Dict[str, Dict[str, VectorStore | LazyVectorStore | ChromaVectorStore]] = {}
# Metadados
_store_meta: Dict[str, Dict[str, Dict[str, int]]] = {}
# Chats em memória (por usuário)
_chats: Dict[str, Dict[str, Dict[str, List[Dict[str, str]]]]] = {}


def _chat_dir(user_id: str) -> Path:
    return DATA_DIR / "_chats" / user_id


def _chat_path(user_id: str, chat_id: str) -> Path:
    return _chat_dir(user_id) / f"{chat_id}.json"


def _load_user_chats(user_id: str) -> Dict[str, Dict[str, Any]]:
    if user_id in _chats:
        return _chats[user_id]

    chats: Dict[str, Dict[str, Any]] = {}
    base = _chat_dir(user_id)
    if base.exists():
        for path in base.glob("*.json"):
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                subject = data.get("subject")
                messages = data.get("messages")
                if isinstance(subject, str) and isinstance(messages, list):
                    chats[path.stem] = {
                        "subject": subject,
                        "messages": messages,
                        "title": data.get("title"),
                        "updated_at": data.get("updated_at"),
                    }
            except (OSError, json.JSONDecodeError) as exc:
                logger.warning("Nao foi possivel carregar chat %s: %s", path, exc)

    _chats[user_id] = chats
    return chats


def _save_chat(user_id: str, chat_id: str, chat: Dict[str, Any]) -> None:
    base = _chat_dir(user_id)
    base.mkdir(parents=True, exist_ok=True)
    path = _chat_path(user_id, chat_id)
    tmp_path = path.with_suffix(".json.tmp")
    payload = {
        "subject": chat.get("subject", ""),
        "messages": chat.get("messages", []),
        "title": chat.get("title"),
        "updated_at": chat.get("updated_at"),
    }
    try:
        tmp_path.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        tmp_path.replace(path)
    except OSError as exc:
        logger.warning("Nao foi possivel salvar chat %s: %s", path, exc)


def _index_path(scope: str, subject: str, user_id: str | None = None) -> Path:
    """Caminho para persistir índice."""
    if scope == "shared":
        return INDEX_DIR / "shared" / subject
    return INDEX_DIR / "user" / user_id / subject


def _subject_folder_candidates(subject: str) -> List[str]:
    """Gera variações de nome de pasta para a matéria (CALCULO_I vs CALCULO I)."""
    normalized = _normalize_subject_for_folder(subject)
    candidates = [normalized, subject, subject.replace("_", " "), subject.replace(" ", "_")]
    seen: set[str] = set()
    ordered: list[str] = []
    for cand in candidates:
        if cand and cand not in seen:
            seen.add(cand)
            ordered.append(cand)
    return ordered


def _resolve_shared_dir(subject: str) -> Path | None:
    """Resolve o diretório shared para a matéria, tentando variações (CALCULO_I vs CALCULO I)."""
    return find_subject_dir(DATA_DIR / SHARED_DIR_NAME, subject)


def _resolve_user_subject_dir(user_id: str, subject: str) -> Path | None:
    """Resolve o diretório do usuário para a matéria."""
    return find_subject_dir(DATA_DIR / user_id, subject)


def _list_supported_files(base_dir: Path | None) -> List[str]:
    if not base_dir or not base_dir.exists() or not base_dir.is_dir():
        return []
    return [
        f.relative_to(base_dir).as_posix()
        for f in base_dir.glob("**/*")
        if f.is_file() and f.suffix.lower() in SUPPORTED_EXTENSIONS
    ]


def _get_shared_store(subject: str) -> Tuple[VectorStore, Dict[str, int]]:
    """Retorna store compartilhado para a matéria (documentos em data/shared/<subject>/)."""
    if subject in _shared_stores:
        return _shared_stores[subject], _store_meta.setdefault("shared", {}).get(subject, {})

    index_path = _index_path("shared", subject)
    use_chroma = False
    store = None
    force_reindex = False

    # ChromaDB: verificar índice PRIMEIRO (evita extrair PDF de 900+ páginas a cada request)
    if USE_CHROMADB:
        try:
            store = ChromaVectorStore(
                collection_name=f"rag_shared_{subject}",
                model_name=EMBEDDING_MODEL,
                chunk_size=CHUNK_SIZE,
                chunk_overlap=CHUNK_OVERLAP,
            )
            loaded = store.load(index_path)
            if loaded and store.chunks:
                # Validar: índice compatível com arquivos atuais? (sem extrair PDF)
                shared_dir = _resolve_shared_dir(subject)
                shared_files = [Path(f).name for f in _list_supported_files(shared_dir)]
                current_files = list(dict.fromkeys(shared_files))
                if current_files:
                    indexed_sources = {c.get("source", "").split("/")[-1] for c in store.chunks}
                    min_chunks = max(1, len(current_files) * 3)  # 3 chunks/file (arquivos pequenos podem ter 1-2)
                    missing_files = set(current_files) - indexed_sources
                    if len(store.chunks) >= min_chunks and not missing_files:
                        logger.info("Índice shared/%s carregado do ChromaDB: %d chunks (sem extrair PDF)", subject, len(store.chunks))
                        meta = {"docs": 0, "chunks": len(store.chunks)}
                        _shared_stores[subject] = store
                        _store_meta.setdefault("shared", {})[subject] = meta
                        return store, meta
                    logger.info(
                        "Índice shared/%s incompleto ou desatualizado (%d chunks, %d arquivos, faltam %s) -> reindexando",
                        subject, len(store.chunks), len(current_files), missing_files or "chunks insuficientes",
                    )
                    force_reindex = True
                else:
                    # shared_dir não existe - usar cache (não há como validar)
                    logger.info("Índice shared/%s carregado do ChromaDB: %d chunks", subject, len(store.chunks))
                    meta = {"docs": 0, "chunks": len(store.chunks)}
                    _shared_stores[subject] = store
                    _store_meta.setdefault("shared", {})[subject] = meta
                    return store, meta
            use_chroma = True
        except Exception as e:
            logger.warning("ChromaDB indisponível, usando FAISS: %s", e)

    # Índice não existe ou não é ChromaDB: carregar docs e indexar
    shared_dir = _resolve_shared_dir(subject)
    logger.info("RAG: carregando shared/%s...", subject)
    docs = load_documents(
        shared_dir or (DATA_DIR / SHARED_DIR_NAME / subject),
        subject,
        include_shared=False,
        base_dir=DATA_DIR,
    )

    chunks_preview = chunk_documents(docs, CHUNK_SIZE, CHUNK_OVERLAP) if docs else []
    use_lazy = len(chunks_preview) > LAZY_INDEX_THRESHOLD and not USE_CHROMADB

    if not use_chroma:
        store = (
            LazyVectorStore(EMBEDDING_MODEL, CHUNK_SIZE, CHUNK_OVERLAP)
            if use_lazy
            else VectorStore(EMBEDDING_MODEL, CHUNK_SIZE, CHUNK_OVERLAP)
        )
    loaded = store.load(index_path) if store else False
    min_chunks_expected = max(1, len(docs) * 2)
    if loaded and docs and len(store.chunks) < min_chunks_expected:
        logger.info("Índice shared/%s desatualizado (%d chunks para %d docs), reindexando", subject, len(store.chunks), len(docs))
        loaded = False
    if not loaded or not docs or force_reindex:
        mode = "ChromaDB" if use_chroma else ("lazy (BM25)" if use_lazy else "FAISS")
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

    subject_dir = _resolve_user_subject_dir(user_id, subject)
    if not subject_dir:
        raise FileNotFoundError(f"Materia não encontrada: {subject}")

    index_path = _index_path("user", subject, user_id)
    use_chroma = False
    store = None
    force_reindex = False

    # ChromaDB: verificar índice PRIMEIRO (evita extrair PDF a cada request)
    if USE_CHROMADB:
        try:
            store = ChromaVectorStore(
                collection_name=f"rag_user_{user_id}_{subject}",
                model_name=EMBEDDING_MODEL,
                chunk_size=CHUNK_SIZE,
                chunk_overlap=CHUNK_OVERLAP,
            )
            loaded = store.load(index_path)
            if loaded and store.chunks:
                # Validar: índice compatível com arquivos atuais? (user + shared)
                user_files = [Path(f).name for f in _list_supported_files(subject_dir)]
                shared_dir = _resolve_shared_dir(subject)
                shared_files = [Path(f).name for f in _list_supported_files(shared_dir)]
                current_files = list(dict.fromkeys(user_files + shared_files))
                indexed_sources = {c.get("source", "").split("/")[-1] for c in store.chunks}
                min_chunks = max(1, len(current_files) * 3)  # 3 chunks/file (arquivos pequenos podem ter 1-2)
                missing_files = set(current_files) - indexed_sources
                if len(store.chunks) >= min_chunks and not missing_files:
                    logger.info("Índice %s/%s carregado do ChromaDB: %d chunks (sem extrair PDF)", user_id, subject, len(store.chunks))
                    meta = {"docs": 0, "chunks": len(store.chunks)}
                    user_stores[subject] = store
                    user_metas[subject] = meta
                    return store, meta
                logger.info(
                    "Índice %s/%s incompleto (%d chunks, %d arquivos, faltam %s) -> reindexando",
                    user_id, subject, len(store.chunks), len(current_files), missing_files or "chunks insuficientes",
                )
                force_reindex = True
            use_chroma = True
        except Exception as e:
            logger.warning("ChromaDB indisponível, usando FAISS: %s", e)

    # Índice não existe: carregar docs e indexar
    logger.info("RAG: carregando documentos de %s/%s...", user_id, subject)
    docs = load_documents(subject_dir, subject, include_shared=True, base_dir=DATA_DIR)
    chunks_preview = chunk_documents(docs, CHUNK_SIZE, CHUNK_OVERLAP) if docs else []
    use_lazy = len(chunks_preview) > LAZY_INDEX_THRESHOLD and not USE_CHROMADB

    if not use_chroma:
        store = (
            LazyVectorStore(EMBEDDING_MODEL, CHUNK_SIZE, CHUNK_OVERLAP)
            if use_lazy
            else VectorStore(EMBEDDING_MODEL, CHUNK_SIZE, CHUNK_OVERLAP)
        )
    loaded = store.load(index_path) if store else False
    min_chunks_expected = max(1, len(docs) * 2)
    if loaded and docs and len(store.chunks) < min_chunks_expected:
        logger.info("Índice user %s/%s desatualizado (%d chunks para %d docs), reindexando", user_id, subject, len(store.chunks), len(docs))
        loaded = False
    if not loaded or not docs or force_reindex:
        mode = "ChromaDB" if use_chroma else ("lazy (BM25)" if use_lazy else "FAISS")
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


def trigger_index_subject(subject: str) -> None:
    """
    Dispara indexação em background para a matéria (shared).
    Carrega documentos, reconstrói o índice e persiste em disco (FAISS) ou ChromaDB.
    Chamado após upload para indexar imediatamente.
    """
    try:
        _get_shared_store(subject)
        logger.info("Indexação concluída para shared/%s", subject)
    except Exception as e:
        logger.exception("Erro ao indexar shared/%s: %s", subject, e)


def trigger_index_user_subject(user_id: str, subject: str) -> None:
    """
    Dispara indexação em background para matéria do usuário.
    Usado após upload em data/<user_id>/<subject>/.
    """
    try:
        _get_user_store(user_id, subject)
        logger.info("Indexação concluída para user %s/%s", user_id, subject)
    except Exception as e:
        logger.exception("Erro ao indexar user %s/%s: %s", user_id, subject, e)


def _clear_chromadb_collection(collection_name: str) -> None:
    """Limpa coleção ChromaDB para forçar reindexação."""
    if not USE_CHROMADB:
        return
    try:
        from app.config import CHROMA_HOST, CHROMA_PORT, CHROMA_PERSIST_PATH
        import chromadb
        from app.core.vectorstore import _sanitize_collection_name

        name = _sanitize_collection_name(collection_name)
        if CHROMA_HOST:
            client = chromadb.HttpClient(host=CHROMA_HOST, port=CHROMA_PORT)
        else:
            from pathlib import Path
            Path(CHROMA_PERSIST_PATH).mkdir(parents=True, exist_ok=True)
            client = chromadb.PersistentClient(path=CHROMA_PERSIST_PATH)
        try:
            coll = client.get_collection(name)
            ids = coll.get()["ids"]
            if ids:
                coll.delete(ids)
                logger.info("ChromaDB coleção %s limpa (%d docs)", name, len(ids))
        except Exception as e:
            logger.debug("ChromaDB coleção %s não existe ou vazia: %s", name, e)
    except Exception as e:
        logger.warning("Erro ao limpar ChromaDB %s: %s", collection_name, e)


def invalidate_shared(subject: str) -> None:
    """Invalida cache compartilhado após upload e remove índice em disco para forçar reindexação."""
    _shared_stores.pop(subject, None)
    _store_meta.get("shared", {}).pop(subject, None)
    for uid in list(_user_stores.keys()):
        _user_stores[uid].pop(subject, None)
        _store_meta.get(uid, {}).pop(subject, None)
    # ChromaDB: limpar coleção shared
    _clear_chromadb_collection(f"rag_shared_{subject}")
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
                _clear_chromadb_collection(f"rag_user_{uid_dir.name}_{subject}")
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


def _normalize_subject_name(name: str) -> str:
    return (name or "").replace(" ", "_").lower()


def _chat_title(chat: Dict[str, Any]) -> str:
    title = (chat.get("title") or "").strip()
    if title:
        return title
    for msg in chat.get("messages", []):
        if msg.get("role") == "user":
            content = (msg.get("content") or "").strip()
            if content:
                return content[:80] + ("..." if len(content) > 80 else "")
    return "Nova conversa"


def _chat_updated_at(chat_id: str, chat: Dict[str, Any], user_id: str) -> str | None:
    updated_at = chat.get("updated_at")
    if updated_at:
        return updated_at
    path = _chat_path(user_id, chat_id)
    if path.exists():
        ts = datetime.fromtimestamp(path.stat().st_mtime, tz=timezone.utc)
        return ts.isoformat()
    return None


def list_user_chats(user_id: str, subject: str | None = None) -> List[Dict[str, Any]]:
    """Lista conversas do usuário, opcionalmente filtradas por matéria."""
    chats = _load_user_chats(user_id)
    summaries: list[Dict[str, Any]] = []

    for chat_id, chat in chats.items():
        chat_subject = chat.get("subject", "")
        if subject and not subject_keys_match(chat_subject, subject):
            continue
        messages = chat.get("messages", [])
        summaries.append({
            "chat_id": chat_id,
            "subject": chat_subject,
            "title": _chat_title(chat),
            "message_count": len(messages),
            "updated_at": _chat_updated_at(chat_id, chat, user_id),
        })

    summaries.sort(key=lambda item: item.get("updated_at") or "", reverse=True)
    return summaries


def get_chats(user_id: str) -> Dict[str, Dict[str, List[Dict[str, str]]]]:
    return _load_user_chats(user_id)


def set_chat(user_id: str, chat_id: str, subject: str, messages: List[Dict[str, str]]) -> None:
    title = None
    for msg in messages:
        if msg.get("role") == "user":
            content = (msg.get("content") or "").strip()
            if content:
                title = content[:80] + ("..." if len(content) > 80 else "")
                break

    chat = {
        "subject": subject,
        "messages": messages,
        "title": title or "Nova conversa",
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }
    _load_user_chats(user_id)[chat_id] = chat
    _save_chat(user_id, chat_id, chat)


def get_chat(user_id: str, chat_id: str) -> Dict | None:
    return _load_user_chats(user_id).get(chat_id)


def get_all_subjects_in_system() -> List[str]:
    """Retorna todas as matérias únicas existentes no sistema (shared + pastas de usuários)."""
    subjects = set()
    
    # 1. Matérias na pasta shared
    shared_dir = DATA_DIR / "shared"
    if shared_dir.exists() and shared_dir.is_dir():
        for p in shared_dir.iterdir():
            if p.is_dir() and not p.name.startswith("_"):
                subjects.add(p.name)
                
    # 2. Matérias nas pastas individuais de usuários
    if DATA_DIR.exists() and DATA_DIR.is_dir():
        for user_folder in DATA_DIR.iterdir():
            if user_folder.is_dir() and not user_folder.name.startswith("_") and user_folder.name != "shared":
                for p in user_folder.iterdir():
                    if p.is_dir() and not p.name.startswith("_"):
                        subjects.add(p.name)
                        
    return sorted(list(subjects))


def list_subjects(user_id: str) -> List[str]:
    """Retorna ids canônicos das matérias atribuídas ao usuário (ou todas para admin master)."""
    from app.services.rbac_service import is_master_admin
    from app.services.test_mode_service import apply_test_mode_filter_ids

    if is_master_admin(user_id):
        keys: set[str] = set()
        for name in get_all_subjects_in_system():
            keys.add(canonical_subject_key(name))
        subject_ids = sorted(keys)
    else:
        subject_ids = list_subject_ids(user_id)

    return apply_test_mode_filter_ids(user_id, subject_ids)

