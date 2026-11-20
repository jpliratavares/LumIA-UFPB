#!/usr/bin/env python3
"""Avaliação independente: usa APENAS test.csv, jamais divide o treino após ajustar."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

from setfit import SetFitModel
from sklearn.metrics import classification_report, confusion_matrix

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from dok_lab.data import read_train_csv  # noqa: E402


def _hash_text(text: str) -> str:
    return hashlib.sha256(" ".join(text.casefold().split()).encode("utf-8")).hexdigest()


def _prediction_to_label(prediction, mapping: dict[str, str], valid: set[str]) -> str:
    if hasattr(prediction, "item"):
        prediction = prediction.item()
    if isinstance(prediction, str) and prediction in valid:
        return prediction
    key = str(prediction)
    if key in mapping:
        return mapping[key]
    raise ValueError(f"Predição inesperada do checkpoint: {prediction!r}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Benchmark independente do SetFit DOK")
    parser.add_argument(
        "--model-dir", type=Path, default=ROOT / "models/checkpoints/setfit-dok-webb"
    )
    parser.add_argument("--test-csv", type=Path, default=ROOT / "data/processed/test.csv")
    args = parser.parse_args()

    manifest_path = args.model_dir / "dok_lab_manifest.json"
    if not manifest_path.is_file() or not args.test_csv.is_file():
        print("Checkpoint/manifesto ou conjunto de teste não encontrado.", file=sys.stderr)
        return 1

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if not manifest.get("evaluation_eligible", False):
        print("Checkpoint de smoke test não pode ser avaliado cientificamente.", file=sys.stderr)
        return 1

    rows = read_train_csv(args.test_csv)
    labels = manifest["labels"]
    if set(labels) != {"dok1", "dok2", "dok3", "dok4"}:
        print("Manifesto contém rótulos inválidos.", file=sys.stderr)
        return 1
    if any(not row.get("text", "").strip() or row.get("label") not in labels for row in rows):
        print("Teste contém texto vazio ou rótulo inválido.", file=sys.stderr)
        return 1
    if any(
        str(row.get("human_validated", "")).strip().lower() not in {"true", "1", "yes"}
        for row in rows
    ):
        print("Teste contém exemplos não validados.", file=sys.stderr)
        return 1
    if any(not row.get("task_family", "").strip() for row in rows):
        print("Teste exige task_family em todas as linhas.", file=sys.stderr)
        return 1
    if set(Counter(row["label"] for row in rows)) != set(labels):
        print("Teste independente deve representar todos os quatro níveis DOK.", file=sys.stderr)
        return 1

    train_path = Path(manifest["train_csv"])
    if args.test_csv.resolve() == train_path.resolve():
        print("Não é permitido avaliar no próprio CSV de treino.", file=sys.stderr)
        return 1
    train_texts = set(manifest.get("train_text_sha256", []))
    test_texts = {_hash_text(row["text"]) for row in rows}
    if train_texts.intersection(test_texts):
        print("Vazamento: textos do teste apareceram no treinamento.", file=sys.stderr)
        return 1
    train_families = set(manifest.get("train_task_families", []))
    test_families = {row["task_family"].strip() for row in rows}
    if train_families.intersection(test_families):
        print("Vazamento: famílias do teste apareceram no treinamento.", file=sys.stderr)
        return 1

    model = SetFitModel.from_pretrained(str(args.model_dir))
    predictions = model.predict([row["text"] for row in rows])
    if hasattr(predictions, "tolist"):
        predictions = predictions.tolist()
    if len(predictions) != len(rows):
        print("Número de predições diferente do número de exemplos.", file=sys.stderr)
        return 1
    try:
        y_pred = [
            _prediction_to_label(pred, manifest["id2label"], set(labels))
            for pred in predictions
        ]
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    y_true = [row["label"] for row in rows]
    report = classification_report(
        y_true, y_pred, labels=labels, zero_division=0, output_dict=True
    )
    matrix = confusion_matrix(y_true, y_pred, labels=labels).tolist()
    printable = classification_report(y_true, y_pred, labels=labels, zero_division=0)
    print(printable)

    run_dir = ROOT / "runs" / f"eval-{hashlib.sha256(args.test_csv.read_bytes()).hexdigest()[:12]}"
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "classification_report.txt").write_text(printable, encoding="utf-8")
    metrics = {
        "n_test": len(rows),
        "labels": labels,
        "classification_report": report,
        "confusion_matrix": matrix,
        "test_csv_sha256": hashlib.sha256(args.test_csv.read_bytes()).hexdigest(),
        "train_csv_sha256": manifest["train_csv_sha256"],
        "model_dir": str(args.model_dir),
    }
    (run_dir / "metrics.json").write_text(
        json.dumps(metrics, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
