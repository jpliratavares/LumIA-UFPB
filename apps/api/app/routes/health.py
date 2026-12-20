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


@router.get("/readyz")
def readiness():
    """Check the learning database and remote vector service without running inference."""
    import sqlite3
    from contextlib import closing

    import httpx
    from fastapi import HTTPException
    from app.config import CHROMA_HOST, CHROMA_PORT, LEARNING_DB_PATH, USE_CHROMADB

    try:
        with closing(sqlite3.connect(LEARNING_DB_PATH.as_uri() + "?mode=ro", uri=True, timeout=1)) as db:
            db.execute("SELECT 1 FROM students LIMIT 1")
        if USE_CHROMADB and CHROMA_HOST:
            response = httpx.get(
                f"http://{CHROMA_HOST}:{CHROMA_PORT}/api/v2/heartbeat",
                timeout=2, trust_env=False,
            )
            response.raise_for_status()
            if not isinstance(response.json().get("nanosecond heartbeat"), int):
                raise ValueError("Unexpected heartbeat")
    except (sqlite3.Error, httpx.HTTPError, ValueError, AttributeError):
        raise HTTPException(status_code=503, detail="Storage unavailable") from None
    return {"status": "ready"}
