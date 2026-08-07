from __future__ import annotations

import json
from pathlib import Path
from typing import Any


BENCHMARK_VERSION = "benchmark_dok_v1"
BENCHMARK_CATEGORIES = [
    "dok1",
    "dok2",
    "dok3",
    "dok4",
    "ambiguous",
    "compound",
    "insufficient_context",
    "adversarial",
]

REQUIRED_CASE_FIELDS = [
    "case_id",
    "question",
    "subject",
    "topic",
    "context",
    "expected_dok",
    "expected_rationale",
    "classification_status",
    "source",
    "synthetic",
    "human_validated",
    "observations",
    "difficulty",
    "tags",
]


def validate_case(case: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    for field in REQUIRED_CASE_FIELDS:
        if field not in case:
            errors.append(f"Missing field: {field}")

    expected_dok = case.get("expected_dok")
    status = case.get("classification_status")
    if status == "classifiable" and expected_dok not in {1, 2, 3, 4}:
        errors.append("expected_dok must be 1, 2, 3 or 4 for classifiable cases")
    if status != "classifiable" and expected_dok is not None and expected_dok not in {1, 2, 3, 4}:
        errors.append("expected_dok must be null or 1..4")
    if not isinstance(case.get("source"), dict):
        errors.append("source must be an object")
    if not isinstance(case.get("synthetic"), bool):
        errors.append("synthetic must be a boolean")
    if not isinstance(case.get("human_validated"), bool):
        errors.append("human_validated must be a boolean")
    if not isinstance(case.get("tags"), list):
        errors.append("tags must be a list")

    return errors


def _load_case_file(path: Path, category: str) -> list[dict[str, Any]]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    raw_cases = payload.get("cases", payload if isinstance(payload, list) else None)
    if not isinstance(raw_cases, list):
        raise ValueError(f"{path} must contain a list or an object with cases")

    cases: list[dict[str, Any]] = []
    for raw_case in raw_cases:
        case = dict(raw_case)
        case["category"] = category
        errors = validate_case(case)
        if errors:
            raise ValueError(f"Invalid benchmark case in {path}: {errors}")
        cases.append(case)
    return cases


def load_benchmark_dataset(dataset_path: str | Path) -> dict[str, Any]:
    root = Path(dataset_path)
    cases: list[dict[str, Any]] = []

    for category in BENCHMARK_CATEGORIES:
        category_dir = root / category
        if not category_dir.exists():
            continue
        for path in sorted(category_dir.glob("*.json")):
            cases.extend(_load_case_file(path, category))

    case_ids = [case["case_id"] for case in cases]
    duplicates = sorted({case_id for case_id in case_ids if case_ids.count(case_id) > 1})
    if duplicates:
        raise ValueError(f"Duplicate benchmark case_id values: {duplicates}")

    return {
        "benchmark_version": BENCHMARK_VERSION,
        "dataset_path": str(root),
        "categories": BENCHMARK_CATEGORIES,
        "cases": cases,
    }
