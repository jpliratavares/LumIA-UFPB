from __future__ import annotations

import csv
import json
from pathlib import Path

from dok_lab.labels import dok_level_to_label


def _iter_lumia_seed_cases(path: Path) -> list[dict]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    cases = payload.get("cases", [])
    if not isinstance(cases, list):
        raise ValueError(f"Formato inválido em {path}: 'cases' deve ser lista.")
    return cases


def load_lumia_benchmark_seeds(root: Path) -> list[dict]:
    """Lê JSONs de seed do benchmark LumIA (`evaluation/benchmark/dataset/dok*/*_seed.json`)."""
    pattern = "*_seed.json"
    rows: list[dict] = []
    for seed_file in sorted(root.glob(f"**/{pattern}")):
        for case in _iter_lumia_seed_cases(seed_file):
            status = case.get("classification_status", "classifiable")
            if status != "classifiable":
                continue
            expected = case.get("expected_dok")
            question = (case.get("question") or "").strip()
            if expected is None or not question:
                continue
            rows.append(
                {
                    "case_id": case.get("case_id", ""),
                    "text": question,
                    "label": dok_level_to_label(int(expected)),
                    "subject": case.get("subject", ""),
                    "source_file": str(seed_file),
                    "human_validated": bool(case.get("human_validated", False)),
                    "synthetic": bool(case.get("synthetic", False)),
                }
            )
    return rows


def write_train_csv(rows: list[dict], output: Path) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = ["text", "label", "case_id", "subject", "source_file", "human_validated", "synthetic"]
    with output.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({key: row.get(key, "") for key in fieldnames})


def read_train_csv(path: Path) -> list[dict]:
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))