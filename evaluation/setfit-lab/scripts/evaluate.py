#!/usr/bin/env python3
"""Evaluate the full contextual pipeline on held-out, human-reviewed cases."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from dok_lab.bge_adapter import BGEReranker
from dok_lab.context_guardrail import INPUT_FORMAT
from dok_lab.contextual_data import LABELS, MANIFEST, gold_case, prediction_label
from dok_lab.retrieval import Retrieval
from dok_lab.prepare_dataset import prepare_dataset
from dok_lab.leakage import corpus_keys
from dok_lab.data import read_train_csv


def text_hash(text: str) -> str:
    return hashlib.sha256(" ".join(text.casefold().split()).encode()).hexdigest()


def validate(rows: list[dict], manifest: dict, test_csv: Path) -> None:
    if manifest.get("evaluation_eligible") is not True or manifest.get("input_format") != INPUT_FORMAT:
        raise ValueError("A avaliação exige um checkpoint contextual elegível")
    if set(manifest["labels"]) != LABELS:
        raise ValueError("Rótulos inválidos no manifesto")
    if not rows or any(not gold_case(row) for row in rows):
        raise ValueError("Teste exige casos revisados e synthetic=false")
    if not all(row["text"].strip() and row["task_family"].strip() and row["thread_id"] for row in rows):
        raise ValueError("Teste exige texto, família e conversa em todas as linhas")
    expected_outcomes = {("classifiable", label) for label in LABELS} | {("abstain", "")}
    if any((row["classification_status"], row["label"]) not in expected_outcomes for row in rows):
        raise ValueError("Use classifiable com rótulo DOK ou abstain com rótulo vazio")
    if {row["label"] for row in rows if row["classification_status"] == "classifiable"} != LABELS:
        raise ValueError("O teste deve representar os quatro níveis DOK")
    if hashlib.sha256(test_csv.read_bytes()).hexdigest() == manifest["train_csv_sha256"]:
        raise ValueError("O teste é idêntico ao conjunto de treino")
    for field, values in (
        ("train_text_sha256", {text_hash(row["text"]) for row in rows}),
        ("train_task_families", {row["task_family"].strip() for row in rows}),
        ("train_thread_ids", {row["thread_id"] for row in rows}),
    ):
        if values.intersection(manifest[field]):
            raise ValueError(f"Sobreposição com treino em {field}")
    shared = corpus_keys(rows).intersection(manifest["train_corpus_keys"])
    if shared:
        kinds = sorted({key.split(":", 1)[0] for key in shared})
        raise ValueError(f"Sobreposição com treino: {', '.join(kinds)}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model-dir", type=Path, default=ROOT / "models/checkpoints/setfit-dok-webb")
    parser.add_argument("--test-csv", type=Path, default=ROOT / "data/processed/test.csv")
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()

    os.environ.setdefault("OMP_NUM_THREADS", "2")
    os.environ.setdefault("MKL_NUM_THREADS", "2")
    try:
        manifest_bytes = (args.model_dir / MANIFEST).read_bytes()
        manifest = json.loads(manifest_bytes)
        rows = read_train_csv(args.test_csv)
        validate(rows, manifest, args.test_csv)
        reranker = BGEReranker() if manifest.get("reranker") else None
        if reranker and (manifest["reranker"], manifest.get("reranker_revision")) != (
            reranker.model_name, reranker.revision
        ):
            raise ValueError("O manifesto aponta para uma revisão de BGE incompatível")
        settings = Retrieval(**manifest["retrieval"])
        cases = prepare_dataset(rows, settings, bool(reranker))
    except (KeyError, TypeError, ValueError, OSError, RuntimeError) as exc:
        parser.error(str(exc))

    from sklearn.metrics import classification_report, confusion_matrix
    from dok_lab.model_input import model_inputs

    ready = [(i, text) for i, (_, text) in enumerate(cases) if text is not None]
    predictions = ["abstain"] * len(rows)
    reasons = Counter(reason for reason, text in cases if text is None)
    if ready:
        from setfit import SetFitModel

        model = SetFitModel.from_pretrained(str(args.model_dir), device="cpu", local_files_only=True)
        accepted, overflow = model_inputs(model, ready)
        reasons["model_token_budget_exceeded"] += overflow
        for start in range(0, len(accepted), 16):
            batch = accepted[start:start + 16]
            values = model.predict([text for _, text in batch], use_labels=False)
            for (i, _), value in zip(batch, values, strict=True):
                predictions[i] = prediction_label(value, manifest)

    expected = [row["label"] or "abstain" for row in rows]
    labels = [*sorted(LABELS), "abstain"]
    outcome_counts = Counter(zip(expected, predictions))
    support = Counter(expected)
    report = {
        "n_test": len(rows),
        "coverage": sum(label != "abstain" for label in predictions) / len(rows),
        "abstention_reasons": dict(reasons),
        "coverage_by_expected_outcome": {
            label: 1 - outcome_counts[label, "abstain"] / support[label]
            for label in labels if support[label]
        },
        "labels": labels,
        "classification_report": classification_report(
            expected, predictions, labels=labels, zero_division=0, output_dict=True
        ),
        "confusion_matrix": confusion_matrix(expected, predictions, labels=labels).tolist(),
        "test_csv_sha256": hashlib.sha256(args.test_csv.read_bytes()).hexdigest(),
        "manifest_sha256": hashlib.sha256(manifest_bytes).hexdigest(),
        "retrieval": manifest["retrieval"],
        "reranker": manifest.get("reranker"),
        "reranker_revision": manifest.get("reranker_revision"),
    }
    args.report.parent.mkdir(parents=True, exist_ok=True)
    with args.report.open("x", encoding="utf-8") as handle:
        json.dump(report, handle, ensure_ascii=False, indent=2)
    print(args.report)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
