"""Cross-partition identity checks for documented corpus relationships."""
import hashlib
import json
import re

from .guardrail_language import normalize


def digest(value):
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def normalized_text(text):
    return " ".join(re.findall(r"\w+", normalize(text)))


def fingerprints(row):
    yield "task_family", row["task_family"].strip()
    yield "thread_id", row["thread_id"].strip()
    for field in ("student_id", "equivalence_id"):
        value = row.get(field, "").strip()
        if value:
            yield field, value
    yield "text", digest(normalized_text(row["text"]))
    history = json.loads(row.get("history_json", "[]"))
    if not isinstance(history, list):
        raise ValueError("history_json must be a list")
    previous = []
    cutoff = row.get("current_sequence")
    for turn in history:
        if cutoff not in (None, "") and turn["sequence"] >= int(cutoff):
            continue
        text = normalized_text(turn["text"])
        if text:
            previous.append(text)
            if len(text.split()) >= 8:
                yield "conversation_content", digest(text)
    if previous:
        yield "history", digest("\n".join(previous))
    current = normalized_text(row["text"])
    if len(current.split()) >= 8:
        yield "conversation_content", digest(current)


def corpus_keys(rows):
    return {
        f"{kind}:{digest(value)}"
        for row in rows
        for kind, value in fingerprints(row)
    }


def require_independent(partitions):
    assigned = {}
    for name, rows in partitions.items():
        for key in corpus_keys(rows):
            previous = assigned.setdefault(key, name)
            if previous != name:
                kind = key.split(":", 1)[0]
                raise ValueError(f"Vazamento entre {previous} e {name}: {kind}")
