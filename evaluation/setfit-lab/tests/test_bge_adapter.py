import sys
from types import SimpleNamespace

import pytest

from dok_lab.bge_adapter import BGEReranker, DEFAULT_MODEL, DEFAULT_REVISION
from dok_lab.context_guardrail import Interaction


def test_bge_limits_batches_and_constructs_weights_lazily(monkeypatch):
    calls = []

    class FakeReranker:
        def __init__(self, model, **kwargs):
            calls.append((model, kwargs))

        def compute_score(self, pairs, **kwargs):
            calls.append((pairs, kwargs))
            return 0.2 if len(pairs) == 1 else [0.1, 0.8]

    monkeypatch.setitem(sys.modules, "FlagEmbedding", SimpleNamespace(FlagReranker=FakeReranker))
    def snapshot(model, **kwargs):
        assert model == DEFAULT_MODEL and kwargs["revision"] == DEFAULT_REVISION
        return "/snapshot"
    monkeypatch.setitem(sys.modules, "huggingface_hub", SimpleNamespace(snapshot_download=snapshot))
    reranker = BGEReranker()
    assert reranker("query", []) == []
    assert calls == []
    entries = [Interaction(str(i), f"passage {i}", "student", "thread", i) for i in range(2)]
    assert reranker("query", entries) == ["1", "0"]
    assert calls[0] == ("/snapshot", {"use_fp16": False, "devices": ["cpu"]})
    assert calls[1] == (
        [["query", "passage 0"], ["query", "passage 1"]],
        {"normalize": False, "batch_size": 4, "max_length": 512},
    )
    assert reranker("query", entries[:1]) == ["0"]
    monkeypatch.setattr(reranker._reranker, "compute_score", lambda *_, **__: [float("nan")])
    with pytest.raises(ValueError, match="invalid scores"):
        reranker("query", entries[:1])
