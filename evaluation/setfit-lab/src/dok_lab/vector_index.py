"""Append-only, per-thread float32 blocks with exact, bounded top-k search."""
from heapq import nsmallest

import numpy as np

BLOCK = 128


class VectorIndex:
    def __init__(self, embedder):
        self.embedder = embedder
        self.pending = {}
        self.blocks = {}
        self.dim = None
        self.allocated = 0

    def append(self, thread, key, text):
        self.pending.setdefault(thread, []).append((key, text))

    def _encode(self, texts, *, documents=False):
        encoder = getattr(self.embedder, "documents", self.embedder) if documents else self.embedder
        vectors = np.asarray(encoder(texts), dtype=np.float32)
        if vectors.ndim != 2 or len(vectors) != len(texts) or not np.isfinite(vectors).all():
            raise ValueError("Invalid embedding batch")
        norms = np.linalg.norm(vectors, axis=1, keepdims=True)
        if np.any(norms == 0) or (self.dim is not None and self.dim != vectors.shape[1]):
            raise ValueError("Invalid embedding dimensions or norms")
        self.dim = vectors.shape[1]
        return vectors / norms

    def search(self, thread, text, eligible, rank, limit, threshold, remaining_bytes):
        pending = self.pending.get(thread, [])
        blocks = self.blocks.setdefault(thread, [])
        while pending:
            batch = pending[:BLOCK]
            vectors = self._encode([text for _, text in batch], documents=True)
            if self.allocated + vectors.nbytes > remaining_bytes:
                # The owning index supplies the available byte budget.
                raise ValueError("Context index memory budget exceeded")
            self.allocated += vectors.nbytes
            if blocks and len(blocks[-1][0]) + len(batch) <= BLOCK:
                keys, previous = blocks.pop()
                vectors = np.concatenate((previous, vectors))
            else:
                keys = []
            blocks.append((keys + [key for key, _ in batch], vectors))
            del pending[:len(batch)]
        if not blocks:
            return []
        query = self._encode([text])[0]
        scored = (
            (-float(score), rank(key), key)
            for keys, matrix in blocks
            for key, score in zip(keys, matrix @ query)
            if score >= threshold and eligible(key[0])
        )
        return [key for _, _, key in nsmallest(limit, scored)]
