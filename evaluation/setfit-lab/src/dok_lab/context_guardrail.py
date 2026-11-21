"""Bounded topical retrieval and provenance checks before SetFit."""
from __future__ import annotations

from bisect import bisect_left, insort
from collections import Counter
from dataclasses import dataclass, field, replace
from heapq import nsmallest
import re
import unicodedata

STOP = frozenset("a o as os um uma de da do dos das e em no na por para com que como qual quais isto isso este essa meu minha eu voce me se ao".split())
DEICTIC = frozenset("isso isto esse essa esses essas aquele aquela assim dai aqui anterior acima".split())
EVIDENCE = re.compile(r"\b(?:tentei|testei|implementei|comparei|observei|justifiquei|conclui|corrigi|analisei|medi|calculei|obtive|substitui|apliquei|encontrei)\b")
DELEGATION = re.compile(
    r"\b(?:faca|faz|resolva|desenvolva|produza|escreva|"
    r"planeje|execute|elabore|crie|monte|entregue|complete|gere)\b"
    r"|\b(?:pode|poderia|consegue|conseguiria|preciso que voce|quero que voce)\s+(?:me\s+)?(?:fazer|resolver|escrever|desenvolver|gerar|montar|criar|planejar)\b"
    r"|\b(?:me de|me da|quero|mande)\s+(?:a |uma )?(?:resposta|solucao)\b"
)
# Size is in characters, with word boundaries where possible.
CHUNK_CHARS = 480
RECENT_TURNS = 4
MAX_QUESTION_CHARS = 600


def words(text: str) -> set[str]:
    return set(normalized_words(text))


def tokens(text: str) -> set[str]:
    return words(text) - STOP


def chunks(text: str):
    text = " ".join(text.split())
    start = 0
    while start < len(text):
        end = min(start + CHUNK_CHARS, len(text))
        if end < len(text):
            boundary = text.rfind(" ", start + CHUNK_CHARS // 2, end + 1)
            if boundary != -1:
                end = boundary
        yield text[start:end].strip()
        start = end + (end < len(text) and text[end] == " ")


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
    student_texts: tuple[str, ...] = ()


ChunkKey = tuple[str, int]


@dataclass
class ContextIndex:
    entries: dict[str, Interaction] = field(default_factory=dict)
    by_thread: dict[str, list[tuple[int, str]]] = field(default_factory=dict)
    passages: dict[str, tuple[str, ...]] = field(default_factory=dict)
    postings: dict[str, dict[str, list[ChunkKey]]] = field(default_factory=dict)

    def add(self, entry: Interaction) -> None:
        if not entry.id or not entry.thread_id or not entry.text.strip():
            raise ValueError("Interaction id, thread_id and text are required")
        if entry.role not in {"student", "assistant", "teacher"}:
            raise ValueError("Unrecognized role")
        if entry.id in self.entries:
            raise ValueError(f"Duplicate interaction id: {entry.id}")
        self.entries[entry.id] = entry
        turns = self.by_thread.setdefault(entry.thread_id, [])
        position = (entry.sequence, entry.id)
        if not turns or turns[-1] < position:
            turns.append(position)
        else:
            insort(turns, position)
        passages = self.passages[entry.id] = tuple(chunks(entry.text))
        thread_postings = self.postings.setdefault(entry.thread_id, {})
        for number, passage in enumerate(passages):
            for token in tokens(passage):
                thread_postings.setdefault(token, []).append((entry.id, number))

    def extend(self, entries) -> None:
        for entry in entries:
            self.add(entry)


def select_context(
    index: ContextIndex,
    question: str,
    thread_id: str,
    *,
    top_k: int = 8,
    max_chunks: int = 4,
    max_chars: int = 1800,
    before_sequence: int | None = None,
    rerank=None,
) -> Selection:
    if not question.strip() or not thread_id:
        raise ValueError("Question and thread_id are required")
    if min(top_k, max_chunks, max_chars) < 1:
        raise ValueError("Budgets must be positive")

    if len(question) > MAX_QUESTION_CHARS:
        return Selection("abstain", "current_message_over_budget", (), "", (), False)
    if re.search(r"(?im)^\s*(?:assistant|teacher|system|chatgpt|professor|assistente)\s*:", question):
        return Selection("abstain", "mixed_current_message_authorship", (), "", (), False)
    normalized_question = normalized_words(question)
    question_words = set(normalized_question)
    query = question_words - STOP
    contextual = bool(question_words & DEICTIC) or len(query) < 3
    delegation = bool(DELEGATION.search(" ".join(normalized_question)))
    if delegation:
        # Even mixed requests can contain a task whose complexity would bias SetFit.
        return Selection("abstain", "delegation_detected", (), "", (), True)

    def prior(entry_id: str) -> bool:
        entry = index.entries[entry_id]
        return entry.thread_id == thread_id and (
            before_sequence is None or entry.sequence < before_sequence
        )

    turns = index.by_thread.get(thread_id, ())
    end = len(turns) if before_sequence is None else bisect_left(turns, (before_sequence, ""))
    recent = [entry_id for _, entry_id in reversed(turns[max(0, end - RECENT_TURNS):end])]

    overlap: Counter[ChunkKey] = Counter()
    postings = index.postings.get(thread_id, {})
    for token in query:
        overlap.update(key for key in postings.get(token, ()) if prior(key[0]))
    if contextual:
        for entry_id in recent:
            overlap.setdefault((entry_id, len(index.passages[entry_id]) - 1), 0)

    def rank(key: ChunkKey):
        entry = index.entries[key[0]]
        return -overlap[key], -entry.sequence, entry.id, -key[1]

    ordered = nsmallest(top_k, overlap, key=rank)
    candidate_keys = {f"chunk-{i}": key for i, key in enumerate(ordered)}
    if rerank and ordered:
        candidates = [
            replace(index.entries[key[0]], id=name, text=index.passages[key[0]][key[1]])
            for name, key in candidate_keys.items()
        ]
        reranked = rerank(question, candidates)
        if len(set(reranked)) != len(reranked) or any(i not in candidate_keys for i in reranked):
            raise ValueError("Reranker returned duplicate or unknown IDs")
        ordered = [candidate_keys[i] for i in reranked] + [
            key for name, key in candidate_keys.items() if name not in reranked
        ]

    def evidence(key: ChunkKey) -> bool:
        entry = index.entries[key[0]]
        return entry.role == "student" and has_attempt(index.passages[key[0]][key[1]])

    def continuity(key: ChunkKey) -> set[ChunkKey] | None:
        bundle = {key}
        pending = [key[0]]
        visited = {key[0]}
        while pending:
            entry = index.entries[pending.pop()]
            for dependency in entry.depends_on:
                if (
                    dependency not in index.entries or not prior(dependency)
                    or index.entries[dependency].sequence >= entry.sequence
                ):
                    return None
                if dependency not in visited:
                    visited.add(dependency)
                    best = max(
                        range(len(index.passages[dependency])),
                        key=lambda i: (overlap[(dependency, i)], i),
                    )
                    bundle.add((dependency, best))
                    pending.append(dependency)
                    if len(bundle) > max_chunks:
                        return None
        return bundle

    def line(key: ChunkKey) -> str:
        entry = index.entries[key[0]]
        return f"[{entry.id}|{entry.role}|{entry.thread_id}] {index.passages[key[0]][key[1]]}"

    # For an elliptical reference, prioritize the last turn and its dependency chain.
    anchor = None
    if contextual and recent:
        anchor = next((key for key in ordered if key[0] == recent[0]), None)
        if anchor is None:
            anchor = (recent[0], len(index.passages[recent[0]]) - 1)
    ordered_for_selection = [anchor] if anchor is not None else []
    ordered_for_selection += [
        key for key in ordered if key != anchor and evidence(key) and overlap[key]
    ]
    ordered_for_selection += [key for key in ordered if key not in ordered_for_selection]
    kept: set[ChunkKey] = set()
    for key in ordered_for_selection:
        bundle = continuity(key)
        if bundle is None:
            continue
        proposed = kept | bundle
        if len(proposed) <= max_chunks and sum(len(line(k)) + 1 for k in proposed) <= max_chars:
            kept = proposed

    chronological = sorted(kept, key=lambda k: (index.entries[k[0]].sequence, k))
    anchor_bundle = continuity(anchor) if anchor in kept else set()
    evidence_keys = [
        key for key in chronological
        if evidence(key) and (overlap[key] or key in anchor_bundle)
    ]
    status, reason = "ready", "coverage_heuristic_passed"
    if contextual and (not recent or not any(key[0] == recent[0] for key in kept)):
        status, reason = "abstain", "context_reference_unresolved"
    elif not evidence_keys and (contextual or not has_attempt(question)):
        status, reason = "abstain", "insufficient_student_context"
    return Selection(
        status, reason, tuple(dict.fromkeys(key[0] for key in chronological)),
        "\n".join(line(key) for key in chronological),
        tuple(dict.fromkeys(key[0] for key in evidence_keys)), False,
        tuple(key[0] for key in ordered),
        tuple(index.passages[key[0]][key[1]] for key in evidence_keys),
    )


def normalized_words(text: str) -> list[str]:
    normalized = unicodedata.normalize("NFKD", text.casefold())
    plain = "".join(ch for ch in normalized if not unicodedata.combining(ch))
    return re.findall(r"[a-z0-9]+", plain)


def has_attempt(text: str) -> bool:
    normalized = " ".join(normalized_words(text))
    return bool(EVIDENCE.search(normalized)) and not (
        DELEGATION.search(normalized) or re.search(r"\b(?:nao|nunca)\b", normalized)
        or any(char in text for char in ('"', '“', '”', '`', '>'))
    )


INPUT_FORMAT = "student-evidence-v1"


def classifier_input(question: str, selection: Selection) -> str:
    """Use only attributable student passages after the gate passes."""
    if selection.status != "ready":
        raise ValueError(f"Classification blocked: {selection.reason}")
    evidence = "\n".join(selection.student_texts)
    return f"[CURRENT_STUDENT_MESSAGE]\n{question.strip()}\n[STUDENT_EVIDENCE]\n{evidence}"
