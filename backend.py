from pathlib import Path
from typing import Dict, List


def load_documents(data_dir: Path, subject: str = "") -> List[Dict[str, str]]:
    docs: List[Dict[str, str]] = []
    if data_dir.exists():
        for path in sorted(data_dir.glob('**/*')):
            if path.is_file() and path.suffix.lower() in {'.txt', '.md'}:
                text = path.read_text(encoding='utf-8', errors='ignore').strip()
                if text:
                    source = f"{subject}/{path.name}" if subject else str(path.name)
                    docs.append({'text': text, 'source': source})
    return docs


def chunk_text(text: str, source: str, chunk_size: int, chunk_overlap: int) -> List[Dict[str, str]]:
    words = text.split()
    chunks: List[Dict[str, str]] = []
    step = max(chunk_size - chunk_overlap, 1)
    for start in range(0, len(words), step):
        piece = ' '.join(words[start : start + chunk_size]).strip()
        if piece:
            chunks.append({'text': piece, 'source': source})
    return chunks


def chunk_documents(docs: List[Dict[str, str]], chunk_size: int, chunk_overlap: int) -> List[Dict[str, str]]:
    chunks: List[Dict[str, str]] = []
    for doc in docs:
        chunks.extend(chunk_text(doc['text'], doc['source'], chunk_size, chunk_overlap))
    return chunks


class VectorStore:
    def __init__(self, model_name: str, chunk_size: int, chunk_overlap: int) -> None:
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap
        self.model = self._load_model(model_name)
        self.index: object | None = None
        self.chunks: List[Dict[str, str]] = []

    @staticmethod
    def _load_model(model_name: str):
        from sentence_transformers import SentenceTransformer

        return SentenceTransformer(model_name)

    def build(self, docs: List[Dict[str, str]]) -> None:
        self.chunks = chunk_documents(docs, self.chunk_size, self.chunk_overlap)
        if not self.chunks:
            self.index = None
            return
        import numpy as np
        import faiss

        embeddings = self.model.encode(
            [c['text'] for c in self.chunks],
            convert_to_numpy=True,
            normalize_embeddings=True,
        )
        dim = embeddings.shape[1]
        self.index = faiss.IndexFlatIP(dim)
        self.index.add(embeddings.astype(np.float32))

    def search(self, query: str, top_k: int) -> List[Dict[str, str]]:
        if self.index is None or not self.chunks:
            return []
        import numpy as np

        query_vec = self.model.encode(
            [query], convert_to_numpy=True, normalize_embeddings=True
        ).astype(np.float32)
        scores, idxs = self.index.search(query_vec, top_k)
        results: List[Dict[str, str]] = []
        for score, idx in zip(scores[0], idxs[0]):
            if idx == -1:
                continue
            chunk = self.chunks[idx]
            results.append(
                {'text': chunk['text'], 'source': chunk['source'], 'score': float(score)}
            )
        return results
