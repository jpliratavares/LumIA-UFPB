"""VectorStore com FAISS, ChromaDB, persistência e score threshold.
Otimizações: multi-threading PyTorch, encode paralelo via ProcessPoolExecutor.
LazyVectorStore: indexação sob demanda (BM25 → embed só chunks relevantes).
ChromaVectorStore: persistência em ChromaDB (Docker ou local)."""
import logging
import os
import pickle
import re
import sys
import threading
from pathlib import Path
from typing import Dict, List, Optional

from app.config import (
    CHUNK_OVERLAP,
    CHUNK_SIZE,
    EMBEDDING_BATCH_SIZE,
    EMBEDDING_MODEL,
    EMBEDDING_WORKERS,
    INDEX_DIR,
    LAZY_INDEX_THRESHOLD,
    LAZY_TOP_K,
    MIN_SCORE_THRESHOLD,
    CHROMA_HOST,
    CHROMA_PORT,
    CHROMA_PERSIST_PATH,
    USE_CHROMADB,
)
from app.core.chunking import chunk_documents

logger = logging.getLogger(__name__)

_MODEL_CACHE: Dict[str, object] = {}
_MODEL_LOCK = threading.Lock()


def _load_embedding_model(model_name: str):
    from sentence_transformers import SentenceTransformer
    import torch

    cached = _MODEL_CACHE.get(model_name)
    if cached is not None:
        return cached

    with _MODEL_LOCK:
        cached = _MODEL_CACHE.get(model_name)
        if cached is not None:
            return cached
        # Configurar threads apenas na primeira carga (set_num_interop_threads só pode ser chamado uma vez)
        num_threads = os.cpu_count() or 4
        torch.set_num_threads(num_threads)
        if not torch.cuda.is_available():
            try:
                torch.set_num_interop_threads(num_threads)
            except RuntimeError:
                pass  # Já foi definido ou trabalho paralelo iniciado
        device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
        model = SentenceTransformer(model_name, device=device)
        _MODEL_CACHE[model_name] = model
        return model


def _encode_chunk_batch(args: tuple) -> "np.ndarray":
    """Worker para ProcessPoolExecutor: carrega model e codifica um subconjunto de chunks."""
    texts, model_name = args
    if not texts:
        return __import__("numpy").np.array([], dtype="float32")
    from sentence_transformers import SentenceTransformer
    import torch

    torch.set_num_threads(max(1, (os.cpu_count() or 4) // 2))
    model = SentenceTransformer(model_name, device="cpu")
    emb = model.encode(
        texts,
        convert_to_numpy=True,
        normalize_embeddings=True,
        batch_size=EMBEDDING_BATCH_SIZE,
        show_progress_bar=False,
    )
    return emb.astype("float32")


class VectorStore:
    """Store vetorial com FAISS, suporte a persistência e filtro por score."""

    def __init__(
        self,
        model_name: str = EMBEDDING_MODEL,
        chunk_size: int = CHUNK_SIZE,
        chunk_overlap: int = CHUNK_OVERLAP,
    ) -> None:
        self.model_name = model_name
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap
        self.model = _load_embedding_model(model_name)
        self.index = None
        self.chunks: List[Dict[str, str]] = []

    def build(self, docs: List[Dict[str, str]]) -> None:
        """Constrói índice FAISS a partir dos documentos."""
        logger.info("VectorStore: chunking %d docs...", len(docs))
        self.chunks = chunk_documents(docs, self.chunk_size, self.chunk_overlap)
        if not self.chunks:
            self.index = None
            return

        texts = [c["text"] for c in self.chunks]
        n_workers = EMBEDDING_WORKERS if EMBEDDING_WORKERS > 0 else max(1, (os.cpu_count() or 4) - 1)
        # Windows: ProcessPoolExecutor (spawn) pode travar; usar sequencial
        if sys.platform == "win32" and n_workers > 1:
            logger.info("VectorStore: Windows detectado, usando modo sequencial (evita travamento)")
            n_workers = 1

        import numpy as np

        if n_workers <= 1 or len(texts) < 100:
            # Sequencial: mais eficiente para poucos chunks
            logger.info("VectorStore: gerando embeddings para %d chunks (batch=%d)...", len(texts), EMBEDDING_BATCH_SIZE)
            embeddings = self.model.encode(
                texts,
                convert_to_numpy=True,
                normalize_embeddings=True,
                batch_size=EMBEDDING_BATCH_SIZE,
                show_progress_bar=False,
            ).astype("float32")
        else:
            # Paralelo: divide chunks entre workers
            from concurrent.futures import ProcessPoolExecutor, as_completed

            chunk_size = max(50, len(texts) // n_workers)
            batches = [
                (texts[i : i + chunk_size], self.model_name)
                for i in range(0, len(texts), chunk_size)
            ]
            logger.info("VectorStore: gerando embeddings em paralelo (%d workers, %d chunks)...", len(batches), len(texts))
            parts = []
            with ProcessPoolExecutor(max_workers=min(n_workers, len(batches))) as ex:
                for part in ex.map(_encode_chunk_batch, batches):
                    parts.append(part)
            embeddings = np.vstack(parts).astype("float32")

        logger.info("VectorStore: construindo índice FAISS...")
        import faiss

        dim = embeddings.shape[1]
        self.index = faiss.IndexFlatIP(dim)
        self.index.add(embeddings)
        logger.info("VectorStore: índice pronto com %d vetores", len(self.chunks))

    def search(
        self,
        query: str,
        top_k: int,
        min_score: float = MIN_SCORE_THRESHOLD,
        source_filter: set[str] | None = None,
    ) -> List[Dict[str, str]]:
        """Busca top-k chunks com score acima do threshold."""
        if self.index is None or not self.chunks or source_filter == set():
            return []

        import numpy as np

        query_vec = self.model.encode(
            [query],
            convert_to_numpy=True,
            normalize_embeddings=True,
        ).astype("float32")
        # Fetch enough candidates that excluded sources cannot displace eligible
        # top-k hits. The unfiltered search remains unchanged.
        search_k = top_k
        if source_filter is not None:
            search_k = min(len(self.chunks), top_k + sum(c["source"] not in source_filter for c in self.chunks))
        scores, idxs = self.index.search(query_vec, search_k)

        results: List[Dict[str, str]] = []
        for score, idx in zip(scores[0], idxs[0]):
            if idx == -1 or score < min_score:
                continue
            chunk = self.chunks[idx]
            if source_filter is not None and chunk["source"] not in source_filter:
                continue
            results.append(
                {
                    "text": chunk["text"],
                    "source": chunk["source"],
                    "score": float(score),
                }
            )
            if len(results) >= top_k:
                break
        return results

    def save(self, path: Path) -> None:
        """Persiste índice e chunks em disco."""
        path.mkdir(parents=True, exist_ok=True)
        if self.index is not None:
            import faiss
            faiss.write_index(self.index, str(path / "index.faiss"))
        with open(path / "chunks.pkl", "wb") as f:
            pickle.dump(self.chunks, f)

    def load(self, path: Path) -> bool:
        """Carrega índice e chunks do disco."""
        index_file = path / "index.faiss"
        chunks_file = path / "chunks.pkl"
        if not index_file.exists() or not chunks_file.exists():
            return False
        try:
            import faiss
            self.index = faiss.read_index(str(index_file))
            with open(chunks_file, "rb") as f:
                self.chunks = pickle.load(f)
            return True
        except Exception as e:
            logger.warning("Falha ao carregar índice em %s: %s", path, e)
            return False


def _sanitize_collection_name(name: str) -> str:
    """Sanitiza nome para coleção ChromaDB (apenas alfanum, underscore, hífen)."""
    return re.sub(r"[^a-zA-Z0-9_-]", "_", name).strip("_") or "default"


class _SentenceTransformerEmbeddingFunction:
    """Embedding function para ChromaDB usando SentenceTransformer."""

    def __init__(self, model_name: str):
        self.model = _load_embedding_model(model_name)
        self._model_name = model_name

    def name(self) -> str:
        """Requerido pelo ChromaDB para validação de embedding function."""
        return "sentence-transformer"

    def __call__(self, input: List[str]) -> List[List[float]]:
        if not input:
            return []
        emb = self.model.encode(
            input,
            convert_to_numpy=True,
            normalize_embeddings=True,
            batch_size=EMBEDDING_BATCH_SIZE,
            show_progress_bar=False,
        )
        return emb.tolist()

    def embed_query(self, input: str | List[str]):
        """Requerido pelo ChromaDB para queries. Retorna lista de arrays numpy (ChromaDB chama .tolist() em cada)."""
        if not input:
            return []
        texts = [input] if isinstance(input, str) else input
        emb = self.model.encode(
            texts,
            convert_to_numpy=True,
            normalize_embeddings=True,
            batch_size=EMBEDDING_BATCH_SIZE,
            show_progress_bar=False,
        )
        return [emb[i] for i in range(len(emb))]


class ChromaVectorStore:
    """Store vetorial com ChromaDB (Docker ou persistente local)."""

    def __init__(
        self,
        collection_name: str,
        model_name: str = EMBEDDING_MODEL,
        chunk_size: int = CHUNK_SIZE,
        chunk_overlap: int = CHUNK_OVERLAP,
    ) -> None:
        self.collection_name = _sanitize_collection_name(collection_name)
        self.model_name = model_name
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap
        self.model = _load_embedding_model(model_name)
        self.embedding_fn = _SentenceTransformerEmbeddingFunction(model_name)
        self._client = None
        self._collection = None
        self.chunks: List[Dict[str, str]] = []

    def _get_client(self):
        if self._client is not None:
            return self._client
        try:
            import chromadb
            if CHROMA_HOST:
                self._client = chromadb.HttpClient(host=CHROMA_HOST, port=CHROMA_PORT)
            else:
                Path(CHROMA_PERSIST_PATH).mkdir(parents=True, exist_ok=True)
                self._client = chromadb.PersistentClient(path=CHROMA_PERSIST_PATH)
            return self._client
        except Exception as e:
            logger.error("ChromaDB não disponível: %s", e)
            raise

    def _get_collection(self):
        if self._collection is not None:
            return self._collection
        client = self._get_client()
        self._collection = client.get_or_create_collection(
            name=self.collection_name,
            embedding_function=self.embedding_fn,
            metadata={"hnsw:space": "cosine"},
        )
        return self._collection

    def build(self, docs: List[Dict[str, str]]) -> None:
        """Constrói índice ChromaDB a partir dos documentos."""
        logger.info("ChromaVectorStore: chunking %d docs...", len(docs))
        self.chunks = chunk_documents(docs, self.chunk_size, self.chunk_overlap)
        if not self.chunks:
            return
        coll = self._get_collection()
        ids = [f"chunk_{i}" for i in range(len(self.chunks))]
        documents = [c["text"] for c in self.chunks]
        metadatas = [{"source": c["source"]} for c in self.chunks]
        existing = coll.get()
        if existing and existing.get("ids"):
            coll.delete(existing["ids"])
        coll.add(ids=ids, documents=documents, metadatas=metadatas)
        logger.info("ChromaVectorStore: índice pronto com %d vetores", len(self.chunks))

    def search(
        self,
        query: str,
        top_k: int,
        min_score: float = MIN_SCORE_THRESHOLD,
        source_filter: set[str] | None = None,
    ) -> List[Dict[str, str]]:
        """Busca top-k chunks com score acima do threshold."""
        if source_filter == set():
            return []
        coll = self._get_collection()
        if coll.count() == 0:
            return []
        results = coll.query(
            query_texts=[query],
            n_results=top_k,
            include=["documents", "metadatas", "distances"],
            **({"where": {"source": {"$in": sorted(source_filter)}}} if source_filter is not None else {}),
        )
        # ChromaDB retorna distances (menor = mais similar para cosine)
        # Converter para score: 1 - (distance / 2) para cosine L2
        out: List[Dict[str, str]] = []
        if results["documents"] and results["documents"][0]:
            for i, doc in enumerate(results["documents"][0]):
                dist = results["distances"][0][i] if results["distances"] else 0
                score = max(0, 1 - (dist / 2)) if dist else 1.0
                if score >= min_score:
                    meta = (results["metadatas"][0] or [{}])[i] or {}
                    if source_filter is not None and meta.get("source") not in source_filter:
                        continue
                    out.append({
                        "text": doc,
                        "source": meta.get("source", "?"),
                        "score": float(score),
                    })
        return out

    def save(self, path: Path) -> None:
        """ChromaDB persiste automaticamente (Docker ou PersistentClient)."""
        pass

    def load(self, path: Path) -> bool:
        """Verifica se a coleção existe e tem dados."""
        try:
            coll = self._get_collection()
            n = coll.count()
            if n > 0:
                # Recuperar chunks para compatibilidade com ensure_store
                res = coll.get(include=["documents", "metadatas"])
                self.chunks = [
                    {"text": d, "source": (m or {}).get("source", "?")}
                    for d, m in zip(res["documents"] or [], res["metadatas"] or [])
                ]
                return True
        except Exception as e:
            logger.warning("ChromaVectorStore load: %s", e)
        return False


def _tokenize(text: str) -> List[str]:
    """Tokenização simples para BM25."""
    text = re.sub(r"\s+", " ", text.lower())
    return [t for t in re.findall(r"\b\w+\b", text) if len(t) > 1]


class LazyVectorStore:
    """
    Store com indexação sob demanda: armazena chunks sem embedding.
    Na busca: BM25 encontra chunks relevantes → embeda só esses → resposta.
    Ideal para PDFs grandes (evita embedar 300+ chunks de uma vez).
    """

    def __init__(
        self,
        model_name: str = EMBEDDING_MODEL,
        chunk_size: int = CHUNK_SIZE,
        chunk_overlap: int = CHUNK_OVERLAP,
    ) -> None:
        self.model_name = model_name
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap
        self.model = None  # Carregado sob demanda
        self.chunks: List[Dict[str, str]] = []

    def _get_model(self):
        if self.model is None:
            self.model = _load_embedding_model(self.model_name)
        return self.model

    def build(self, docs: List[Dict[str, str]]) -> None:
        """Chunking apenas (sem embedding)."""
        logger.info("LazyVectorStore: chunking %d docs (sem embedding)...", len(docs))
        self.chunks = chunk_documents(docs, self.chunk_size, self.chunk_overlap)
        logger.info("LazyVectorStore: %d chunks prontos para busca sob demanda", len(self.chunks))

    def search(
        self,
        query: str,
        top_k: int,
        min_score: float = MIN_SCORE_THRESHOLD,
        source_filter: set[str] | None = None,
    ) -> List[Dict[str, str]]:
        """BM25 → top K chunks → embed só esses → busca semântica."""
        chunks = self.chunks if source_filter is None else [c for c in self.chunks if c["source"] in source_filter]
        if not chunks:
            return []

        try:
            from rank_bm25 import BM25Okapi
        except ImportError:
            logger.warning("rank_bm25 não instalado. Usando fallback sem BM25.")
            return self._search_fallback(query, top_k, min_score, chunks)

        # BM25: encontra chunks mais relevantes para a pergunta
        tokenized_corpus = [_tokenize(c["text"]) for c in chunks]
        bm25 = BM25Okapi(tokenized_corpus)
        tokenized_query = _tokenize(query)
        if not tokenized_query:
            return []

        scores = bm25.get_scores(tokenized_query)
        top_indices = sorted(range(len(scores)), key=lambda i: scores[i], reverse=True)[:LAZY_TOP_K]
        candidate_chunks = [chunks[i] for i in top_indices if scores[i] > 0]

        if not candidate_chunks:
            return []

        # Embeda só os candidatos (não os 300+ chunks)
        model = self._get_model()
        texts = [c["text"] for c in candidate_chunks]
        embeddings = model.encode(
            texts,
            convert_to_numpy=True,
            normalize_embeddings=True,
            batch_size=min(32, len(texts)),
            show_progress_bar=False,
        ).astype("float32")

        # Busca semântica entre os candidatos
        query_vec = model.encode(
            [query],
            convert_to_numpy=True,
            normalize_embeddings=True,
        ).astype("float32")

        import numpy as np
        scores_sem = np.dot(embeddings, query_vec.T).flatten()
        ranked = sorted(range(len(scores_sem)), key=lambda i: scores_sem[i], reverse=True)

        results: List[Dict[str, str]] = []
        for i in ranked[:top_k]:
            score = float(scores_sem[i])
            if score >= min_score:
                chunk = candidate_chunks[i]
                results.append({"text": chunk["text"], "source": chunk["source"], "score": score})
        return results

    def _search_fallback(self, query: str, top_k: int, min_score: float, chunks: list | None = None) -> List[Dict[str, str]]:
        """Fallback: embeda todos os chunks (lento, use só se BM25 indisponível)."""
        model = self._get_model()
        candidates = (self.chunks if chunks is None else chunks)[:LAZY_TOP_K]
        texts = [c["text"] for c in candidates]
        embeddings = model.encode(texts, convert_to_numpy=True, normalize_embeddings=True).astype("float32")
        query_vec = model.encode([query], convert_to_numpy=True, normalize_embeddings=True).astype("float32")
        import numpy as np
        scores = np.dot(embeddings, query_vec.T).flatten()
        ranked = sorted(range(len(scores)), key=lambda i: scores[i], reverse=True)
        return [
            {"text": candidates[i]["text"], "source": candidates[i]["source"], "score": float(scores[i])}
            for i in ranked[:top_k]
            if scores[i] >= min_score
        ]

    def save(self, path: Path) -> None:
        """Persiste apenas chunks (sem índice FAISS)."""
        path.mkdir(parents=True, exist_ok=True)
        with open(path / "lazy_chunks.pkl", "wb") as f:
            pickle.dump(self.chunks, f)
        (path / "lazy.flag").touch()

    def load(self, path: Path) -> bool:
        """Carrega chunks do disco."""
        chunks_file = path / "lazy_chunks.pkl"
        if not chunks_file.exists():
            return False
        try:
            with open(chunks_file, "rb") as f:
                self.chunks = pickle.load(f)
            return True
        except Exception as e:
            logger.warning("Falha ao carregar lazy chunks em %s: %s", path, e)
            return False
