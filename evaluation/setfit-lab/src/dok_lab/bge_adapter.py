"""Optional BGE reranker adapter. Loaded only when explicitly requested."""
from __future__ import annotations
from .context_guardrail import Interaction

DEFAULT_MODEL = "BAAI/bge-reranker-v2-m3"

class BGEReranker:
    """FlagEmbedding cross-encoder adapter; only shortlist candidates are scored."""

    def __init__(self, model_name: str = DEFAULT_MODEL, *, use_fp16: bool = False):
        try:
            from FlagEmbedding import FlagReranker
        except ImportError as exc:
            raise RuntimeError(
                "BGE is optional: install FlagEmbedding separately to enable it"
            ) from exc
        self._reranker = FlagReranker(model_name, use_fp16=use_fp16)

    def __call__(self, question: str, candidates: list[Interaction]) -> list[str]:
        if not candidates:
            return []
        scores = self._reranker.compute_score(
            [[question, item.text] for item in candidates],
            normalize=False,
        )
        if len(candidates) == 1:
            scores = [scores] if isinstance(scores, (int, float)) else list(scores)
        return [
            entry.id for entry, score in sorted(
                zip(candidates, scores),
                key=lambda pair: (-float(pair[1]), pair[0].id),
            )
        ]
