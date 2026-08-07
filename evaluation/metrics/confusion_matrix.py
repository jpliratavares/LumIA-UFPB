from __future__ import annotations

from typing import Any


def build_confusion_matrix(results: list[dict[str, Any]]) -> dict[str, Any]:
    labels = [1, 2, 3, 4]
    index = {label: position for position, label in enumerate(labels)}
    matrix = [[0 for _ in labels] for _ in labels]

    for result in results:
        expected = result.get("expected_dok")
        predicted = result.get("predicted_dok")
        if expected in index and predicted in index:
            matrix[index[expected]][index[predicted]] += 1

    return {"labels": labels, "matrix": matrix}
