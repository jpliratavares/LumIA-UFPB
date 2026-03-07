"""Rotas de health e warmup."""
import logging

from fastapi import APIRouter

from app.core.vectorstore import VectorStore
from app.config import EMBEDDING_MODEL, CHUNK_SIZE, CHUNK_OVERLAP

logger = logging.getLogger(__name__)
router = APIRouter(tags=["health"])

_warmup_done = False


@router.get("/health")
def health():
    return {"status": "ok"}


@router.post("/warmup")
def warmup():
    """Carrega modelo de embeddings para reduzir latência na primeira pergunta."""
    global _warmup_done
    if _warmup_done:
        return {"status": "ok", "warmed": True}
    try:
        store = VectorStore(EMBEDDING_MODEL, CHUNK_SIZE, CHUNK_OVERLAP)
        store.build([])
        _warmup_done = True
        return {"status": "ok", "warmed": True}
    except Exception as exc:
        logger.warning("Warmup falhou: %s", exc)
        return {"status": "ok", "warmed": False, "error": str(exc)}
