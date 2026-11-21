"""Pre-classification contextual coverage guardrail for the experimental DOK lab.

The guardrail does not assign DOK labels. It tracks student-authored evidence,
retrieves topical chunks and their dependencies, and abstains when context is
insufficient to interpret a deictic/elliptical request. Scores are retrieval
heuristics, not calibrated confidence or measures of student learning.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Iterable
import re
import unicodedata

STOP = frozenset("a o as os um uma de da do dos das e em no na por para com que como qual quais isto isso este essa meu minha eu você voce me se ao".split())
DEICTIC = frozenset("isso isto esse essa aquele aquela assim daí dai aqui anterior acima acontece".split())
EVIDENCE_TERMS = ("tentei", "testei", "implementei", "comparei", "observei", "hipotese", "hipótese", "justifiquei", "conclui", "resultado", "erro", "corrigi", "analisei", "medi")
DELEGATION_TERMS = ("faça", "faca", "resolva", "desenvolva", "produza", "escreva", "planeje", "execute", "elabore")

def tokens(text: str) -> set[str]:
    normalized = unicodedata.normalize("NFKD", text.casefold())
    ascii_text = "".join(ch for ch in normalized if not unicodedata.combining(ch))
    return {x for x in re.findall(r"[a-z0-9]+", ascii_text) if x not in STOP and len(x) > 2}

@dataclass(frozen=True)
class Interaction:
    id: str
    text: str
    role: str
    thread_id: str
    sequence: int
    depends_on: tuple[str, ...] = ()

@dataclass(frozen=True)
class Selection:
    status: str
    reason: str
    selected_ids: tuple[str, ...]
    context: str
    evidence_ids: tuple[str, ...]
    delegation_detected: bool
    ranked_ids: tuple[str, ...] = ()

@dataclass
class ContextIndex:
    """Incremental index; all prior interactions are indexed once, not reranked per query."""
    entries: dict[str, Interaction] = field(default_factory=dict)
    by_thread: dict[str, list[str]] = field(default_factory=dict)
    features: dict[str, set[str]] = field(default_factory=dict)

    def add(self, entry: Interaction) -> None:
        if not entry.id or not entry.thread_id or not entry.text.strip():
            raise ValueError("Interaction id, thread_id and text are required")
        if entry.role not in {"student", "assistant", "teacher"}:
            raise ValueError("Unrecognized role")
        if entry.id in self.entries:
            raise ValueError(f"Duplicate interaction id: {entry.id}")
        self.entries[entry.id] = entry
        self.features[entry.id] = tokens(entry.text)
        self.by_thread.setdefault(entry.thread_id, []).append(entry.id)
        self.by_thread[entry.thread_id].sort(key=lambda i: (self.entries[i].sequence, i))

    def extend(self, entries: Iterable[Interaction]) -> None:
        for entry in entries:
            self.add(entry)

# Callable receives query and candidate interactions in lexical-retrieval order;
# must return IDs sorted by descending relevance. For BGE, supply an adapter.
Rerank = Callable[[str, list[Interaction]], list[str]]

def select_context(
    index: ContextIndex,
    question: str,
    thread_id: str,
    *,
    top_k: int = 8,
    max_chunks: int = 4,
    max_chars: int = 1800,
    rerank: Rerank | None = None,
) -> Selection:
    """Select evidence before classification, preserving authorship and dependencies.

    All records are incrementally indexed; only this thread is scanned. The
    optional reranker sees at most top_k candidates. This is not a DOK predictor.
    """
    if not question.strip() or not thread_id:
        raise ValueError("Question and thread_id are required")
    if min(top_k, max_chunks, max_chars) < 1:
        raise ValueError("Budgets must be positive")

    ids = index.by_thread.get(thread_id, [])
    qtokens = tokens(question)
    entries = [index.entries[i] for i in ids]
    # Retrieval does not optimize for a DOK label; evidence and continuity are
    # considered only during the coverage check.
    ordered = sorted(
        entries,
        key=lambda e: (
            -len(qtokens & index.features[e.id]),
            -e.sequence,
            e.id,
        ),
    )
    candidates = ordered[:top_k]
    if rerank and candidates:
        reranked_ids = rerank(question, candidates)
        valid = {entry.id for entry in candidates}
        if len(set(reranked_ids)) != len(reranked_ids) or any(i not in valid for i in reranked_ids):
            raise ValueError("Reranker returned duplicate or unknown IDs")
        ranking = reranked_ids + [e.id for e in candidates if e.id not in reranked_ids]
    else:
        ranking = [e.id for e in candidates]

    # Include a nearby student attempt and explicit dependency edges where
    # possible, even if semantic ranking misses them.
    selected: list[str] = ranking[:max_chunks]
    def add_related(candidate_id: str) -> None:
        if candidate_id not in selected and candidate_id in index.entries and len(selected) < max_chunks:
            selected.append(candidate_id)

    for entry_id in list(selected):
        entry = index.entries[entry_id]
        for dependency in entry.depends_on:
            if dependency in index.entries and index.entries[dependency].thread_id == thread_id:
                add_related(dependency)
        preceding = [e for e in entries if e.sequence < entry.sequence and e.role == "student"]
        if preceding:
            add_related(preceding[-1].id)

    # Reserve a slot for a student-authored attempt if the context is otherwise
    # dominated by assistant text. Do not mistake assistant reasoning for student evidence.
    student_evidence = [
        e for e in reversed(entries)
        if e.role == "student" and any(term in e.text.casefold() for term in EVIDENCE_TERMS)
    ]
    if student_evidence and not any(index.entries[i].id in {e.id for e in student_evidence} for i in selected):
        evidence = student_evidence[0].id
        if len(selected) == max_chunks:
            selected[-1] = evidence
        else:
            selected.append(evidence)

    # Retain chronological order and enforce an actual character budget.
    selected = sorted(set(selected), key=lambda i: (index.entries[i].sequence, i))
    lines: list[str] = []
    kept: list[str] = []
    used = 0
    for entry_id in selected:
        e = index.entries[entry_id]
        line = f"[{e.id}|{e.role}|{e.thread_id}] {e.text.strip()}"
        if used + len(line) + 1 > max_chars:
            continue
        kept.append(entry_id)
        lines.append(line)
        used += len(line) + 1

    evidence_ids = tuple(
        i for i in kept
        if index.entries[i].role == "student"
        and any(term in index.entries[i].text.casefold() for term in EVIDENCE_TERMS)
    )
    norm_question = tokens(question)
    contextual_reference = bool(norm_question & DEICTIC) or len(norm_question) < 3
    delegation = any(term in question.casefold() for term in DELEGATION_TERMS)
    if delegation and not evidence_ids:
        status, reason = "abstain", "delegation_without_student_evidence"
    elif contextual_reference and not kept:
        status, reason = "abstain", "context_reference_unresolved"
    elif contextual_reference and not evidence_ids and not any(
        qtokens & index.features[i] for i in kept if index.entries[i].role == "student"
    ):
        status, reason = "abstain", "insufficient_student_context"
    else:
        status, reason = "ready", "context_retrieved_not_cognitively_validated"
    return Selection(
        status=status, reason=reason, selected_ids=tuple(kept),
        context="\n".join(lines), evidence_ids=evidence_ids,
        delegation_detected=delegation, ranked_ids=tuple(ranking),
    )

def classifier_input(question: str, selection: Selection) -> str:
    """Build the bounded input only when the pre-classification gate passes."""
    if selection.status != "ready":
        raise ValueError(f"Classification blocked: {selection.reason}")
    return f"[CONTEXT]\n{selection.context or '(no previous interaction)'}\n[CURRENT_STUDENT_MESSAGE]\n{question}"
