from __future__ import annotations

from typing import Any


TRACKED_METRICS = ("accuracy", "macro_f1", "weighted_f1", "coverage")


def _round(value: float) -> float:
    return round(value, 4)


def compare_run_reports(base: dict[str, Any], candidate: dict[str, Any]) -> dict[str, Any]:
    base_metrics = base.get("metrics", {})
    candidate_metrics = candidate.get("metrics", {})
    base_by_case = {result["case_id"]: result for result in base.get("results", [])}
    candidate_by_case = {result["case_id"]: result for result in candidate.get("results", [])}
    changed_cases = []
    for case_id in sorted(set(base_by_case) & set(candidate_by_case)):
        base_result = base_by_case[case_id]
        candidate_result = candidate_by_case[case_id]
        if base_result.get("predicted_dok") != candidate_result.get("predicted_dok") or base_result.get("correct") != candidate_result.get("correct"):
            changed_cases.append(
                {
                    "case_id": case_id,
                    "base_predicted_dok": base_result.get("predicted_dok"),
                    "candidate_predicted_dok": candidate_result.get("predicted_dok"),
                    "base_correct": bool(base_result.get("correct")),
                    "candidate_correct": bool(candidate_result.get("correct")),
                }
            )

    return {
        "base_run": base["run"],
        "candidate_run": candidate["run"],
        "metric_deltas": {
            metric: _round(float(candidate_metrics.get(metric, 0.0)) - float(base_metrics.get(metric, 0.0)))
            for metric in TRACKED_METRICS
        },
        "changed_cases": changed_cases,
    }
