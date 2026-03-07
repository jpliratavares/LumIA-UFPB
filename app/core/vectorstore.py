"""VectorStore com FAISS, persistência e score threshold.
Otimizações: multi-threading PyTorch, encode paralelo via ProcessPoolExecutor.
LazyVectorStore: indexação sob demanda (BM25 → embed só chunks relevantes)."""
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
    ) -> List[Dict[str, str]]:
        """Busca top-k chunks com score acima do threshold."""
        if self.index is None or not self.chunks:
            return []

        import numpy as np

        query_vec = self.model.encode(
            [query],
            convert_to_numpy=True,
            normalize_embeddings=True,
        ).astype("float32")
        scores, idxs = self.index.search(query_vec, top_k)

        results: List[Dict[str, str]] = []
        for score, idx in zip(scores[0], idxs[0]):
            if idx == -1 or score < min_score:
                continue
            chunk = self.chunks[idx]
            results.append(
                {
                    "text": chunk["text"],
                    "source": chunk["source"],
                    "score": float(score),
                }
            )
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
    ) -> List[Dict[str, str]]:
        """BM25 → top K chunks → embed só esses → busca semântica."""
        if not self.chunks:
            return []

        try:
            from rank_bm25 import BM25Okapi
        except ImportError:
            logger.warning("rank_bm25 não instalado. Usando fallback sem BM25.")
            return self._search_fallback(query, top_k, min_score)

        # BM25: encontra chunks mais relevantes para a pergunta
        tokenized_corpus = [_tokenize(c["text"]) for c in self.chunks]
        bm25 = BM25Okapi(tokenized_corpus)
        tokenized_query = _tokenize(query)
        if not tokenized_query:
            return []

        scores = bm25.get_scores(tokenized_query)
        top_indices = sorted(range(len(scores)), key=lambda i: scores[i], reverse=True)[:LAZY_TOP_K]
        candidate_chunks = [self.chunks[i] for i in top_indices if scores[i] > 0]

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

    def _search_fallback(self, query: str, top_k: int, min_score: float) -> List[Dict[str, str]]:
        """Fallback: embeda todos os chunks (lento, use só se BM25 indisponível)."""
        model = self._get_model()
        texts = [c["text"] for c in self.chunks[:LAZY_TOP_K]]
        embeddings = model.encode(texts, convert_to_numpy=True, normalize_embeddings=True).astype("float32")
        query_vec = model.encode([query], convert_to_numpy=True, normalize_embeddings=True).astype("float32")
        import numpy as np
        scores = np.dot(embeddings, query_vec.T).flatten()
        ranked = sorted(range(len(scores)), key=lambda i: scores[i], reverse=True)
        return [
            {"text": self.chunks[i]["text"], "source": self.chunks[i]["source"], "score": float(scores[i])}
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
