"""Bounded topical retrieval and provenance checks before SetFit."""
from __future__ import annotations

from bisect import bisect_left
from collections import Counter
import json
from dataclasses import dataclass, field, replace
from heapq import nsmallest
from functools import cache
import re
from .guardrail_language import UNTRUSTED, delegation, evidence_spans, normalize
from .retrieval import Retrieval, SentenceEmbedder

STOP = frozenset("a o as os um uma de da do dos das e em no na por para com que como qual quais isto isso este essa meu minha eu voce me se ao".split())
DEICTIC = frozenset("isso isto esse essa esses essas aquele aquela assim dai aqui anterior acima".split())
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
    records: tuple[dict, ...] = ()
    current_evidence: tuple[str, ...] = ()
    complementary: bool = False
    attributed_evidence: tuple[dict, ...] = ()


ChunkKey = tuple[str, int]


@dataclass
class ContextIndex:
    settings: Retrieval = field(default_factory=Retrieval)
    embedder: object = None
    estimated_bytes: int = 0
    chunk_count: int = 0
    vectors: object = field(init=False, default=None)
    entries: dict[str, Interaction] = field(default_factory=dict)
    by_thread: dict[str, list[tuple[int, str]]] = field(default_factory=dict)
    passages: dict[str, tuple[str, ...]] = field(default_factory=dict)
    postings: dict[str, dict[str, list[ChunkKey]]] = field(default_factory=dict)

    def __post_init__(self):
        if self.settings.mode != "lexical":
            from .vector_index import VectorIndex

            self.vectors = VectorIndex(self.embedder or SentenceEmbedder(self.settings))

    def add(self, entry: Interaction) -> None:
        if not entry.id or not entry.thread_id or not entry.text.strip():
            raise ValueError("Interaction id, thread_id and text are required")
        if entry.role not in {"student", "assistant", "teacher"}:
            raise ValueError("Unrecognized role")
        if entry.id in self.entries:
            raise ValueError(f"Duplicate interaction id: {entry.id}")
        turns = self.by_thread.get(entry.thread_id, [])
        position = (entry.sequence, entry.id)
        offset = bisect_left(turns, (entry.sequence, ""))
        if offset < len(turns) and turns[offset][0] == entry.sequence:
            raise ValueError("Duplicate sequence in conversation")
        if self.estimated_bytes + 4 * len(entry.text) > self.settings.index_bytes:
            raise ValueError("Context index memory budget exceeded")
        pieces = tuple(chunks(entry.text))
        features = [tokens(passage) for passage in pieces]
        charge = (
            512 + 4 * (len(entry.id) + len(entry.thread_id) + len(entry.text))
            + sum(256 + len(passage) * 4 + sum(128 + 4 * len(token) for token in terms)
                  for passage, terms in zip(pieces, features))
            + sum(64 + 4 * len(dep) for dep in entry.depends_on)
        )
        vector_bytes = self.vectors.allocated if self.vectors else 0
        if (self.chunk_count + len(pieces) > self.settings.index_chunks
                or self.estimated_bytes + charge + vector_bytes > self.settings.index_bytes):
            raise ValueError("Context index memory/chunk budget exceeded")
        self.estimated_bytes += charge
        self.chunk_count += len(pieces)
        self.entries[entry.id] = entry
        turns = self.by_thread.setdefault(entry.thread_id, [])
        turns.insert(offset, position)
        passages = self.passages[entry.id] = pieces
        thread_postings = self.postings.setdefault(entry.thread_id, {})
        for number, passage in enumerate(passages):
            if self.vectors:
                self.vectors.append(entry.thread_id, (entry.id, number), passage)
            for token in features[number]:
                thread_postings.setdefault(token, []).append((entry.id, number))

    def extend(self, entries) -> None:
        for entry in entries:
            self.add(entry)


def select_context(
    index: ContextIndex,
    question: str,
    thread_id: str,
    *,
    top_k: int | None = None,
    max_chunks: int | None = None,
    max_chars: int | None = None,
    before_sequence: int | None = None,
    rerank=None,
) -> Selection:
    top_k = index.settings.candidates if top_k is None else top_k
    max_chunks = index.settings.chunks if max_chunks is None else max_chunks
    max_chars = index.settings.chars if max_chars is None else max_chars
    if not question.strip() or not thread_id:
        raise ValueError("Question and thread_id are required")
    if min(top_k, max_chunks, max_chars) < 1:
        raise ValueError("Budgets must be positive")

    if len(question) > MAX_QUESTION_CHARS:
        return Selection("abstain", "current_message_over_budget", (), "", (), False)
    if UNTRUSTED.search(normalize(question)):
        return Selection("abstain", "mixed_or_manipulated_current_message", (), "", (), False)
    query = tokens(question)
    contextual = bool(words(question) & DEICTIC) or len(query) < 3
    if delegation(question):
        return Selection("abstain", "delegation_detected", (), "", (), True)
    current_evidence = evidence_spans(question)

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

    pool_size = top_k + index.settings.complement
    lexical = nsmallest(pool_size, overlap, key=rank)
    vector = []
    if index.vectors:
        vector_query = question
        if contextual and recent:
            vector_query += " " + index.passages[recent[0]][-1]
        vector = index.vectors.search(
            thread_id, vector_query, prior, rank, pool_size, index.settings.min_cosine,
            index.settings.index_bytes - index.estimated_bytes,
        )
    if index.settings.mode == "vector":
        pool = vector
    elif index.settings.mode == "hybrid":
        fusion = Counter()
        for ranking in (lexical, vector):
            for position, key in enumerate(ranking, 1):
                fusion[key] += 1 / (20 + position)
        pool = nsmallest(pool_size, fusion, key=lambda key: (-fusion[key], rank(key)))
    else:
        pool = lexical
    ordered = pool[:top_k]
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

    semantic = set(vector)

    @cache
    def spans(entry_id):
        entry = index.entries[entry_id]
        return evidence_spans(entry.text) if entry.role == "student" else ()

    def evidence(key: ChunkKey) -> bool:
        return len(index.passages[key[0]]) == 1 and bool(spans(key[0]))

    def relevant(key: ChunkKey) -> bool:
        entry = index.entries[key[0]]
        distance = index.entries[recent[0]].sequence - entry.sequence if recent else 0
        # An unresolved reference on its own must not revive an unrelated old attempt.
        if contextual and len(query - DEICTIC - {"acontece", "funciona", "foi", "entendi"}) < 2:
            return False
        return distance <= 20 and (overlap[key] >= 2 or key in semantic)

    def continuity(key: ChunkKey, *, complete=False) -> set[ChunkKey] | None:
        bundle = {key}
        if complete:
            count = len(index.passages[key[0]])
            if count > max_chunks:
                return None
            bundle = {(key[0], number) for number in range(count)}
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
                    pending.append(dependency)
                    for number in range(len(index.passages[dependency])):
                        bundle.add((dependency, number))
                        if len(bundle) > max_chunks:
                            return None
        return bundle

    def complete_evidence(key, available):
        entry = index.entries[key[0]]
        passages = index.passages[entry.id]
        if entry.role != "student" or any((entry.id, n) not in available for n in range(len(passages))):
            return ()
        return spans(entry.id)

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
    primary_evidence = [key for key in ordered if key != anchor and evidence(key) and relevant(key)]
    ordered_for_selection += primary_evidence
    kept: set[ChunkKey] = set()

    def include(key):
        bundle = continuity(key, complete=key == anchor)
        if bundle is None:
            return
        proposed = kept | bundle
        if len(proposed) <= max_chunks and sum(len(line(k)) + 1 for k in proposed) <= max_chars:
            kept.update(bundle)

    for key in ordered_for_selection:
        include(key)
    anchor_bundle = continuity(anchor, complete=True) if anchor in kept else set()

    def selected_evidence():
        return {key[0] for key in kept if (relevant(key) or key in anchor_bundle)
                and complete_evidence(key, kept)}

    complementary = False
    if not current_evidence and not selected_evidence():
        for key in pool[top_k:]:
            if relevant(key) and evidence(key):
                include(key)
                if selected_evidence():
                    complementary = True
                    break
    for key in ordered:
        include(key)

    chronological = sorted(kept, key=lambda k: (index.entries[k[0]].sequence, k))
    evidence_ids = selected_evidence()
    evidence_keys = [key for key in chronological if key[0] in evidence_ids and key[1] == 0]
    records = tuple(
        {"role": index.entries[key[0]].role,
         "turn": index.entries[key[0]].sequence,
         "chunk": key[1] + 1,
         "of": len(index.passages[key[0]]),
         "depends_on": [index.entries[dep].sequence for dep in index.entries[key[0]].depends_on],
         "kind": "information",
         "text": index.passages[key[0]][key[1]]}
        for key in chronological
    )
    status, reason = "ready", "coverage_heuristic_passed"
    if contextual and not anchor_bundle:
        status, reason = "abstain", "context_reference_unresolved"
    elif not evidence_keys and not current_evidence:
        status, reason = "abstain", "insufficient_student_context"
    return Selection(
        status, reason, tuple(dict.fromkeys(key[0] for key in chronological)),
        "\n".join(line(key) for key in chronological),
        tuple(dict.fromkeys(key[0] for key in evidence_keys)), False,
        tuple(key[0] for key in ordered),
        tuple(span for key in evidence_keys for span in complete_evidence(key, kept)),
        records, current_evidence, complementary,
        tuple({"role": "student", "turn": index.entries[key[0]].sequence,
               "spans": complete_evidence(key, kept)} for key in evidence_keys),
    )


def normalized_words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", normalize(text))


INPUT_FORMAT = "context-provenance-v2"


def classifier_input(question: str, selection: Selection) -> str:
    """Serialize provenance and distinguish task context from evidence spans."""
    if selection.status != "ready":
        raise ValueError(f"Classification blocked: {selection.reason}")
    return json.dumps({
        "current": {"role": "student", "text": question.strip(),
                    "evidence": selection.current_evidence},
        "history": selection.records,
        "student_evidence": selection.attributed_evidence,
    }, ensure_ascii=False, separators=(",", ":"))
