"""Shared contextual case format for training, evaluation and inference."""
from __future__ import annotations

import json

from .context_guardrail import ContextIndex, Interaction, classifier_input, select_context

MANIFEST = "dok_lab_manifest.json"
LABELS = frozenset({"dok1", "dok2", "dok3", "dok4"})


def index_history(data: list[dict]) -> ContextIndex:
    if not isinstance(data, list):
        raise ValueError("History must be a JSON array of interactions")
    index = ContextIndex()
    for row in data:
        if not isinstance(row, dict) or any(
            not isinstance(row.get(key), str) for key in ("id", "text", "role", "thread_id")
        ):
            raise ValueError("History requires string id, text, role and thread_id")
        dependencies = row.get("depends_on", [])
        if type(row.get("sequence")) is not int or not (
            isinstance(dependencies, list) and all(isinstance(value, str) for value in dependencies)
        ):
            raise ValueError("History requires integer sequence and a list of dependency IDs")
        index.add(Interaction(
            row["id"], row["text"], row["role"], row["thread_id"], row["sequence"],
            tuple(dependencies),
        ))
    return index


def contextual_case(row: dict, *, rerank=None):
    """Read a case whose history contains only turns prior to the current message."""
    history = index_history(json.loads(row["history_json"]))
    thread_id = row["thread_id"]
    if any(item.thread_id != thread_id for item in history.entries.values()):
        raise ValueError("Case history must belong to its declared thread")
    question = row["text"]
    decision = select_context(history, question, thread_id, rerank=rerank)
    return decision, classifier_input(question, decision) if decision.status == "ready" else None


def gold_case(row: dict) -> bool:
    return (
        str(row.get("human_validated", "")).strip().lower() in {"true", "1", "yes"}
        and str(row.get("synthetic", "")).strip().lower() in {"false", "0", "no"}
    )


def prediction_label(value, manifest: dict) -> str:
    if hasattr(value, "item"):
        value = value.item()
    if isinstance(value, str) and value in LABELS:
        return value
    label = manifest["id2label"].get(str(value))
    if label not in LABELS:
        raise ValueError(f"Unexpected SetFit output: {value!r}")
    return label
