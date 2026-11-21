#!/usr/bin/env python3
"""Prepare balanced synthetic DOK40 candidates for a technical smoke training only."""
import argparse
import csv
import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT.parent / "benchmark/dataset/candidates/dok40_synthetic_candidates_v1.json"
OUTPUT = ROOT / "data/processed/dok40_smoke_train.csv"
LABELS = {f"dok{i}" for i in range(1, 5)}

def prepare(source: Path, output: Path) -> None:
    payload = json.loads(source.read_text(encoding="utf-8"))
    cases = payload["cases"]
    counts = Counter()
    seen = set()
    rows = []
    for case in cases:
        label = f'dok{case["expected_dok"]}'
        text = case["question"].strip()
        key = " ".join(text.casefold().split())
        if label not in LABELS or not text or key in seen:
            raise ValueError("Invalid or duplicate DOK40 candidate")
        if case.get("human_validated") is not False or case.get("synthetic") is not True:
            raise ValueError("This workflow only accepts explicitly unvalidated synthetic cases")
        seen.add(key)
        counts[label] += 1
        rows.append({"text": text, "label": label, "case_id": case["case_id"],
                     "task_family": case.get("task_family", case["case_id"]),
                     "human_validated": "false", "synthetic": "true"})
    if len(rows) != 40 or any(counts[f"dok{i}"] != 10 for i in range(1, 5)):
        raise ValueError(f"Expected 40 candidates (10/class); found {dict(counts)}")
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print(f"Prepared 40 synthetic unvalidated candidates: {dict(counts)}")

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, default=SOURCE)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    args = parser.parse_args()
    prepare(args.source, args.output)
