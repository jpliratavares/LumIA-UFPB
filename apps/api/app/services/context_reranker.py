"""Optional BGE reranker for the DOK context window.

Disabled by default. Enable LUMIA_DOK_RERANKER_ENABLED=1 and install
sentence-transformers with PyTorch to use BAAI/bge-reranker-v2-m3.
Failure falls back to a bounded recent dialogue; no silent model substitution.
"""
import asyncio
import logging
import os

logger = logging.getLogger(__name__)
_MODEL = None
_MODEL_NAME = "BAAI/bge-reranker-v2-m3"


def _bounded_history(history: list[dict], max_candidates: int = 12) -> list[dict]:
    # The current message is last and must not be included as its own context.
    prior = history[:-1] if history else []
    return [
        {"role": item["role"], "content": str(item.get("content", ""))[:800]}
        for item in prior[-max_candidates:]
        if item.get("role") in ("user", "assistant") and item.get("content")
    ]


def _rerank_sync(question: str, candidates: list[dict], top_k: int) -> list[dict]:
    global _MODEL
    if _MODEL is None:
        from sentence_transformers import CrossEncoder
        _MODEL = CrossEncoder(_MODEL_NAME, trust_remote_code=False)
    pairs = [(question, item["content"]) for item in candidates]
    scores = _MODEL.predict(pairs)
    ranked = sorted(range(len(candidates)), key=lambda i: float(scores[i]), reverse=True)[:top_k]
    # Preserve chronology for the selected context.
    return [candidates[i] for i in sorted(ranked)]


async def select_dok_history(question: str, history: list[dict]) -> tuple[list[dict], str]:
    candidates = _bounded_history(history)
    top_k = 6
    if os.getenv("LUMIA_DOK_RERANKER_ENABLED", "0") != "1" or not candidates:
        return candidates[-top_k:], "recent_history"
    try:
        selected = await asyncio.to_thread(_rerank_sync, question, candidates, top_k)
        return selected, _MODEL_NAME
    except Exception as exc:
        logger.warning("DOK reranker unavailable; falling back to recent context: %s", exc)
        return candidates[-top_k:], "recent_history_fallback"
