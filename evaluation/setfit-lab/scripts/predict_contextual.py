#!/usr/bin/env python3
"""Experimental context-aware SetFit inference; not scientific evaluation."""
from __future__ import annotations
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from dok_lab.context_guardrail import ContextIndex, Interaction, classifier_input, select_context


def read_history(path: Path) -> ContextIndex:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise ValueError("History must be a JSON array of interactions")
    index = ContextIndex()
    for row in data:
        index.add(Interaction(
            id=str(row["id"]), text=str(row["text"]),
            role=str(row["role"]), thread_id=str(row["thread_id"]),
            sequence=int(row["sequence"]),
            depends_on=tuple(str(v) for v in row.get("depends_on", [])),
        ))
    return index


def classify(question: str, thread_id: str, index: ContextIndex, model_dir: Path,
             rerank=None) -> dict:
    # IMPORTANT: no SetFit or model weights loaded until gate passes.
    decision = select_context(index, question, thread_id, rerank=rerank)
    response = {
        "status": decision.status, "reason": decision.reason,
        "context_ids": list(decision.selected_ids),
        "student_evidence_ids": list(decision.evidence_ids),
        "delegation_detected": decision.delegation_detected,
        "methodology": "experimental_contextual_smoke_not_validated",
    }
    if decision.status != "ready":
        response["dok"] = None
        return response

    from setfit import SetFitModel

    model = SetFitModel.from_pretrained(str(model_dir))
    value = model.predict([classifier_input(question, decision)])[0]
    index_value = int(value)
    if not 0 <= index_value < 4:
        raise ValueError(f"Unexpected SetFit output: {value!r}")
    response["dok"] = f"dok{index_value + 1}"
    response["warning"] = (
        "The original DOK40 SetFit checkpoint was trained on isolated synthetic prompts, "
        "not contextual evidence. This prediction is not validated."
    )
    return response


def main() -> int:
    parser = argparse.ArgumentParser(description="LumIA experimental contextual SetFit inference")
    parser.add_argument("--history-json", type=Path, required=True)
    parser.add_argument("--thread-id", required=True)
    parser.add_argument("--text", required=True)
    parser.add_argument("--model-dir", type=Path, default=ROOT / "models/checkpoints/setfit-dok-webb")
    parser.add_argument("--use-bge-reranker", action="store_true", help="Optional heavy BGE v2-m3 reranking; requires FlagEmbedding")
    args = parser.parse_args()
    try:
        reranker = None
        if args.use_bge_reranker:
            from dok_lab.bge_adapter import BGEReranker
            reranker = BGEReranker()
        result = classify(args.text, args.thread_id, read_history(args.history_json), args.model_dir, rerank=reranker)
    except (ValueError, KeyError, OSError, RuntimeError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
