from __future__ import annotations

from typing import Any

from evaluation.metrics.confusion_matrix import build_confusion_matrix


def _round(value: float) -> float:
    return round(value, 4)


def _confidence_bucket(confidence: float) -> str:
    if confidence >= 0.75:
        return "high"
    if confidence >= 0.45:
        return "medium"
    return "low"


def compute_metrics(results: list[dict[str, Any]]) -> dict[str, Any]:
    classifiable = [
        result
        for result in results
        if result.get("expected_dok") in {1, 2, 3, 4}
        and result.get("classification_status", "classifiable") == "classifiable"
    ]
    special_cases = [
        result
        for result in results
        if result.get("expected_dok") in {1, 2, 3, 4}
        and result.get("classification_status", "classifiable") != "classifiable"
    ]
    covered = [result for result in classifiable if result.get("predicted_dok") in {1, 2, 3, 4}]
    correct = [result for result in classifiable if result.get("correct")]
    total = len(classifiable)

    per_dok: dict[str, dict[str, float | int]] = {}
    f1_values: list[float] = []
    for label in [1, 2, 3, 4]:
        true_positive = sum(1 for result in covered if result["expected_dok"] == label and result["predicted_dok"] == label)
        false_positive = sum(1 for result in covered if result["expected_dok"] != label and result["predicted_dok"] == label)
        false_negative = sum(1 for result in covered if result["expected_dok"] == label and result["predicted_dok"] != label)
        precision = true_positive / (true_positive + false_positive) if true_positive + false_positive else 0.0
        recall = true_positive / (true_positive + false_negative) if true_positive + false_negative else 0.0
        f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
        f1_values.append(f1)
        per_dok[str(label)] = {
            "precision": _round(precision),
            "recall": _round(recall),
            "f1": _round(f1),
            "support": sum(1 for result in classifiable if result.get("expected_dok") == label),
        }

    comparison_summary = {"exact": 0, "underestimated": 0, "overestimated": 0, "uncovered": 0}
    for result in classifiable:
        expected = result.get("expected_dok")
        predicted = result.get("predicted_dok")
        if predicted not in {1, 2, 3, 4}:
            comparison_summary["uncovered"] += 1
        elif predicted == expected:
            comparison_summary["exact"] += 1
        elif predicted < expected:
            comparison_summary["underestimated"] += 1
        else:
            comparison_summary["overestimated"] += 1

    confidence_calibration = {
        "high": {"total": 0, "correct": 0, "accuracy": 0.0},
        "medium": {"total": 0, "correct": 0, "accuracy": 0.0},
        "low": {"total": 0, "correct": 0, "accuracy": 0.0},
    }
    for result in covered:
        bucket = _confidence_bucket(float(result.get("confidence") or 0.0))
        confidence_calibration[bucket]["total"] += 1
        if result.get("correct"):
            confidence_calibration[bucket]["correct"] += 1
    for bucket in confidence_calibration.values():
        bucket["accuracy"] = _round(bucket["correct"] / bucket["total"]) if bucket["total"] else 0.0

    return {
        "total_cases": len(results),
        "classifiable_cases": total,
        "special_case_count": len(special_cases),
        "evaluated_cases": len(covered),
        "correct_cases": len(correct),
        "accuracy": _round(len(correct) / total) if total else 0.0,
        "macro_f1": _round(sum(f1_values) / len(f1_values)) if f1_values else 0.0,
        "weighted_f1": _round(
            sum(float(per_dok[str(label)]["f1"]) * int(per_dok[str(label)]["support"]) for label in [1, 2, 3, 4]) / total
        ) if total else 0.0,
        "coverage": _round(len(covered) / total) if total else 0.0,
        "per_dok": per_dok,
        "confusion_matrix": build_confusion_matrix(classifiable),
        "normalized_confusion_matrix": _normalize_matrix(build_confusion_matrix(classifiable)),
        "comparison_summary": comparison_summary,
        "confidence_calibration": confidence_calibration,
    }


def _normalize_matrix(confusion_matrix: dict[str, Any]) -> dict[str, Any]:
    normalized = []
    for row in confusion_matrix["matrix"]:
        total = sum(row)
        normalized.append([_round(value / total) if total else 0.0 for value in row])
    return {"labels": confusion_matrix["labels"], "matrix": normalized}
