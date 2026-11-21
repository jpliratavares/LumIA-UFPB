"""Run retrieval in a separate process when it loads neural weights."""
import contextlib
from dataclasses import asdict
import json
import subprocess
import sys

if __name__ == "__main__":
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    __package__ = "dok_lab"


from .bge_adapter import BGEReranker
from .contextual_data import contextual_case
from .retrieval import Retrieval, SentenceEmbedder


def prepare(rows, settings, use_bge):
    embedder = SentenceEmbedder(settings) if settings.mode != "lexical" else None
    reranker = BGEReranker() if use_bge else None
    return [
        (decision.reason, text)
        for decision, text in (
            contextual_case(row, settings=settings, embedder=embedder, rerank=reranker)
            for row in rows
        )
    ]


def prepare_dataset(rows, settings, use_bge):
    if settings.mode == "lexical" and not use_bge:
        return prepare(rows, settings, use_bge)
    # The process boundary releases weights, tensor allocator pages and caches
    # before SetFit starts. Keep individual learner text out of command arguments.
    result = subprocess.run(
        [sys.executable, __file__],
        input=json.dumps([rows, asdict(settings), use_bge]),
        stdout=subprocess.PIPE, text=True,
    )
    if result.returncode:
        raise RuntimeError(f"Context preparation failed (exit {result.returncode})")
    return json.loads(result.stdout)


if __name__ == "__main__":
    rows, settings, use_bge = json.load(sys.stdin)
    with contextlib.redirect_stdout(sys.stderr):
        prepared = prepare(rows, Retrieval(**settings), use_bge)
    json.dump(prepared, sys.stdout, ensure_ascii=True)
