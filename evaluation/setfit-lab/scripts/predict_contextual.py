#!/usr/bin/env python3
"""Experimental context-aware SetFit inference; not scientific evaluation."""
from __future__ import annotations
import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from dok_lab.context_guardrail import INPUT_FORMAT, ContextIndex, classifier_input, select_context
from dok_lab.contextual_data import MANIFEST, index_history, prediction_label
from dok_lab.model_input import model_inputs
from dok_lab.bge_adapter import BGEReranker


def read_history(path: Path) -> ContextIndex:
    return index_history(json.loads(path.read_text(encoding="utf-8")))

def classify(question: str, thread_id: str, index: ContextIndex, model_dir: Path,
             rerank=None, before_sequence=None) -> dict:
    # IMPORTANT: no SetFit or model weights loaded until gate passes.
    decision = select_context(index, question, thread_id, rerank=rerank,
                              before_sequence=before_sequence)
    if isinstance(rerank, BGEReranker):
        rerank.release()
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

    manifest = json.loads((model_dir / MANIFEST).read_text(encoding="utf-8"))
    if manifest.get("input_format") != INPUT_FORMAT:
        raise ValueError("Checkpoint was not trained with the contextual input format")
    if (manifest.get("reranker"), manifest.get("reranker_revision")) != (
        getattr(rerank, "model_name", None), getattr(rerank, "revision", None)
    ):
        raise ValueError("Checkpoint and inference must use the same reranker configuration")

    from setfit import SetFitModel

    model = SetFitModel.from_pretrained(str(model_dir), device="cpu", local_files_only=True)
    text = classifier_input(question, decision)
    if model_inputs(model, [(0, text)])[1]:
        response.update(status="abstain", reason="model_token_budget_exceeded", dok=None)
        return response
    value = model.predict([text], use_labels=False)[0]
    response["dok"] = prediction_label(value, manifest)
    response["evaluation_eligible"] = manifest.get("evaluation_eligible") is True
    return response


def main() -> int:
    parser = argparse.ArgumentParser(description="LumIA experimental contextual SetFit inference")
    parser.add_argument("--history-json", type=Path, required=True)
    parser.add_argument("--thread-id", required=True)
    parser.add_argument("--text", required=True)
    parser.add_argument("--before-sequence", type=int, help="Exclude turns at or after this sequence")
    parser.add_argument("--model-dir", type=Path, default=ROOT / "models/checkpoints/setfit-dok-webb")
    parser.add_argument("--use-bge-reranker", action="store_true", help="Optional heavy BGE v2-m3 reranking; requires FlagEmbedding")
    args = parser.parse_args()
    os.environ.setdefault("OMP_NUM_THREADS", "2")
    os.environ.setdefault("MKL_NUM_THREADS", "2")
    try:
        reranker = None
        if args.use_bge_reranker:
            reranker = BGEReranker()
        result = classify(args.text, args.thread_id, read_history(args.history_json), args.model_dir,
                          rerank=reranker, before_sequence=args.before_sequence)
    except (ValueError, KeyError, TypeError, OSError, RuntimeError, ImportError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
