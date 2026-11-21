"""Optional BGE cross-encoder over the bounded lexical shortlist."""
from __future__ import annotations

from math import isfinite
from numbers import Real

from .context_guardrail import Interaction

DEFAULT_MODEL = "BAAI/bge-reranker-v2-m3"
DEFAULT_REVISION = "953dc6f6f85a1b2dbfca4c34a2796e7dde08d41e"


class BGEReranker:
    def __init__(self):
        self.model_name = DEFAULT_MODEL
        self.revision = DEFAULT_REVISION
        self._reranker = None

    def release(self) -> None:
        self._reranker = None

    def __call__(self, question: str, candidates: list[Interaction]) -> list[str]:
        if not candidates:
            return []
        if self._reranker is None:
            try:
                from FlagEmbedding import FlagReranker
                from huggingface_hub import snapshot_download
            except ImportError as exc:
                raise RuntimeError("Install FlagEmbedding to enable BGE") from exc
            snapshot = snapshot_download(
                self.model_name, revision=self.revision, max_workers=2,
                allow_patterns=["*.json", "*.model", "*.safetensors"],
            )
            self._reranker = FlagReranker(snapshot, use_fp16=False, devices=["cpu"])
        raw_scores = self._reranker.compute_score(
            [[question, item.text] for item in candidates],
            normalize=False, batch_size=4, max_length=512,
        )
        scores = [raw_scores] if isinstance(raw_scores, Real) else list(raw_scores)
        if len(scores) != len(candidates) or any(not isfinite(float(score)) for score in scores):
            raise ValueError("BGE returned invalid scores")
        return [
            entry.id for entry, _ in sorted(
                zip(candidates, scores), key=lambda pair: -float(pair[1])
            )
        ]
