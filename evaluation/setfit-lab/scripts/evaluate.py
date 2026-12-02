#!/usr/bin/env python3
"""Avalia checkpoint SetFit (accuracy + relatório por classe)."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from setfit import SetFitModel
from sklearn.metrics import classification_report
from sklearn.model_selection import train_test_split

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from dok_lab.data import read_train_csv  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Avaliação local do modelo SetFit DOK")
    parser.add_argument(
        "--model-dir",
        type=Path,
        default=ROOT / "models" / "checkpoints" / "setfit-dok-webb",
    )
    parser.add_argument(
        "--train-csv",
        type=Path,
        default=ROOT / "data" / "processed" / "train.csv",
    )
    parser.add_argument("--test-size", type=float, default=0.25)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    if not args.model_dir.is_dir():
        print(f"Modelo não encontrado: {args.model_dir}", file=sys.stderr)
        return 1
    if not args.train_csv.is_file():
        print(f"CSV não encontrado: {args.train_csv}", file=sys.stderr)
        return 1

    rows = read_train_csv(args.train_csv)
    texts = [r["text"] for r in rows]
    labels = [r["label"] for r in rows]

    if len(set(labels)) < 2 or len(rows) < 4:
        print("Dados insuficientes para split de avaliação.", file=sys.stderr)
        return 1

    _x_train, x_test, _y_train, y_test = train_test_split(
        texts,
        labels,
        test_size=args.test_size,
        random_state=args.seed,
        stratify=labels if len(rows) >= 8 else None,
    )

    model = SetFitModel.from_pretrained(str(args.model_dir))
    preds = model.predict(x_test)
    if hasattr(preds, "tolist"):
        preds = preds.tolist()

    report = classification_report(y_test, preds, zero_division=0)
    print(report)

    run_dir = ROOT / "runs" / f"eval-{args.seed}"
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "classification_report.txt").write_text(report, encoding="utf-8")
    (run_dir / "metrics.json").write_text(
        json.dumps(
            {
                "n_test": len(x_test),
                "model_dir": str(args.model_dir),
                "train_csv": str(args.train_csv),
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())