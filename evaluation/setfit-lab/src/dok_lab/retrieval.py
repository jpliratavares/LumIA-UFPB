"""Versioned retrieval settings and a reusable CPU sentence embedder."""
from collections import OrderedDict
from dataclasses import dataclass
import os

MODEL = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
REVISION = "e8f8c211226b894fcb81acc59f3b34ba3efd5f42"


@dataclass(frozen=True)
class Retrieval:
    mode: str = "lexical"
    candidates: int = 8
    chunks: int = 4
    chars: int = 1800
    index_chunks: int = 50000
    index_bytes: int = 64 * 1024 * 1024
    document_cache_bytes: int = 4 * 1024 * 1024
    min_cosine: float = 0.42
    complement: int = 8
    semantic_model: str = MODEL
    semantic_revision: str = REVISION

    def __post_init__(self):
        if self.mode not in {"lexical", "vector", "hybrid"}:
            raise ValueError("Invalid retrieval mode")
        limits = (self.candidates, self.chunks, self.chars, self.index_chunks,
                  self.index_bytes, self.complement)
        if any(type(limit) is not int or limit < 1 for limit in limits):
            raise ValueError("Retrieval limits must be positive integers")
        if type(self.document_cache_bytes) is not int or self.document_cache_bytes < 0:
            raise ValueError("Invalid document cache budget")
        if not 0 < self.min_cosine <= 1:
            raise ValueError("min_cosine must be in (0, 1]")


class SentenceEmbedder:
    def __init__(self, settings: Retrieval):
        self.settings = settings
        self.model = None
        self.cache = OrderedDict()
        self.cache_bytes = 0

    def __call__(self, texts):
        if self.model is None:
            from sentence_transformers import SentenceTransformer

            self.model = SentenceTransformer(
                self.settings.semantic_model, revision=self.settings.semantic_revision,
                device="cpu", local_files_only=os.environ.get("HF_HUB_OFFLINE") == "1",
            )
        return self.model.encode(
            texts, batch_size=16, normalize_embeddings=True, show_progress_bar=False,
        )

    def documents(self, texts):
        import numpy as np

        rows = {}
        for text in texts:
            if text in self.cache:
                rows[text] = self.cache[text][0]
                self.cache.move_to_end(text)
        missing = list(dict.fromkeys(text for text in texts if text not in rows))
        if missing:
            for text, vector in zip(missing, self(missing), strict=True):
                vector = vector.copy()
                rows[text] = vector
                charge = vector.nbytes + 4 * len(text) + 256
                if charge > self.settings.document_cache_bytes:
                    continue
                while self.cache_bytes + charge > self.settings.document_cache_bytes:
                    _, (_, released) = self.cache.popitem(last=False)
                    self.cache_bytes -= released
                self.cache[text] = (vector, charge)
                self.cache_bytes += charge
        return np.stack([rows[text] for text in texts])

    def release(self):
        self.model = None
        self.cache.clear()
        self.cache_bytes = 0
