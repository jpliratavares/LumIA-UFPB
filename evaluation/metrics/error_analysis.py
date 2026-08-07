from __future__ import annotations

from collections import Counter
from typing import Any


VERBS = (
    "analise",
    "avalie",
    "compare",
    "explique",
    "justifique",
    "desenvolva",
    "defina",
    "liste",
    "identifique",
    "calcule",
    "resolva",
)


def _counter_dict(counter: Counter[Any]) -> dict[str, int]:
    return {str(key): value for key, value in sorted(counter.items(), key=lambda item: str(item[0]))}


def _verb_for(question: str) -> str:
    normalized = question.lower()
    for verb in VERBS:
        if verb in normalized:
            return verb
    return "unknown"


def analyze_errors(results: list[dict[str, Any]]) -> dict[str, Any]:
    errors = [
        result
        for result in results
        if result.get("expected_dok") in {1, 2, 3, 4} and not result.get("correct")
    ]
    return {
        "total_errors": len(errors),
        "by_subject": _counter_dict(Counter(result.get("subject") or "unknown" for result in errors)),
        "by_expected_dok": _counter_dict(Counter(result.get("expected_dok") for result in errors)),
        "by_predicted_dok": _counter_dict(Counter(result.get("predicted_dok") for result in errors)),
        "by_topic": _counter_dict(Counter(result.get("topic") or "unknown" for result in errors)),
        "by_category": _counter_dict(Counter(result.get("category") or "unknown" for result in errors)),
        "by_strategy": _counter_dict(Counter(result.get("comparison") or "unknown" for result in errors)),
        "by_verb": _counter_dict(Counter(_verb_for(result.get("question") or "") for result in errors)),
        "low_confidence_errors": sum(1 for result in errors if float(result.get("confidence") or 0.0) < 0.45),
        "insufficient_context_errors": sum(
            1
            for result in errors
            if result.get("classification_status") == "insufficient_context"
            or result.get("category") == "insufficient_context"
        ),
        "cases": errors,
    }
