from pathlib import Path
from typing import Dict, List
import threading
import os

_MODEL_CACHE: Dict[str, object] = {}
_MODEL_LOCK = threading.Lock()

# Diretório compartilhado para materiais enviados via upload
SHARED_DIR_NAME = "shared"


def load_documents(data_dir: Path, subject: str = "", include_shared: bool = True, base_dir: Path | None = None) -> List[Dict[str, str]]:
    """
    Carrega documentos de uma matéria.
    
    Se include_shared=True, também carrega documentos da pasta compartilhada (data/shared/<subject>/).
    Isso permite que uploads feitos por um usuário sejam vistos por todos os usuários com a mesma matéria.
    
    Args:
        data_dir: Diretório específico do usuário/matéria
        subject: Nome da matéria (usado para gerar source)
        include_shared: Se True, inclui arquivos compartilhados
        base_dir: Diretório base (DATA_DIR) - se None, tenta inferir de data_dir
    """
    docs: List[Dict[str, str]] = []
    
    # Carregar documentos específicos do usuário
    if data_dir.exists():
        for path in sorted(data_dir.glob('**/*')):
            if path.is_file() and path.suffix.lower() in {'.txt', '.md'}:
                text = path.read_text(encoding='utf-8', errors='ignore').strip()
                if text:
                    source = f"{subject}/{path.name}" if subject else str(path.name)
                    docs.append({'text': text, 'source': source})
    
    # Carregar documentos compartilhados (uploads de qualquer usuário)
    if include_shared and subject:
        # Se base_dir não foi fornecido, tenta inferir (data_dir.parent.parent = DATA_DIR)
        if base_dir is None:
            base_dir = data_dir.parent.parent
        
        shared_subject_dir = base_dir / "shared" / subject
        print(f"[DEBUG] Procurando arquivos compartilhados em: {shared_subject_dir}")
        if shared_subject_dir.exists():
            print(f"[DEBUG] Pasta compartilhada existe")
            for path in sorted(shared_subject_dir.glob('**/*')):
                if path.is_file() and path.suffix.lower() in {'.txt', '.md'}:
                    text = path.read_text(encoding='utf-8', errors='ignore').strip()
                    if text:
                        source = f"{subject}/{path.name}"
                        print(f"[DEBUG] Carregando arquivo compartilhado: {source}")
                        docs.append({'text': text, 'source': source})
        else:
            print(f"[DEBUG] Pasta compartilhada NÃO existe")
    
    print(f"[DEBUG] Total de documentos carregados para {subject}: {len(docs)}")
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
        import torch

        # Check cache without lock first
        cached = _MODEL_CACHE.get(model_name)
        if cached is not None:
            return cached
        
        # Acquire lock for actual loading
        with _MODEL_LOCK:
            # Double-check after acquiring lock
            cached = _MODEL_CACHE.get(model_name)
            if cached is not None:
                return cached
            
            # Load with proper device handling
            device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
            model = SentenceTransformer(model_name, device=device)
            _MODEL_CACHE[model_name] = model
            return model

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
