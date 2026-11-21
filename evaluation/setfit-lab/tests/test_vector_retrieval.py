from dok_lab.context_guardrail import ContextIndex, Interaction, select_context
from dok_lab.retrieval import Retrieval


class Encoder:
    def __init__(self):
        self.calls = []

    def __call__(self, texts):
        self.calls.append(tuple(texts))
        return [[1, 0] if any(cue in text for cue in ("curva", "pico", "inclinação"))
                 else [0, 1] for text in texts]


def test_vectors_reuse_documents_and_respect_scope_and_time():
    encoder = Encoder()
    index = ContextIndex(Retrieval(mode="hybrid"), encoder)
    index.extend([
        Interaction("source", "A curva não sobe porque a derivada é nula.", "student", "t", 1),
        Interaction("claim", "A curva não sobe porque a derivada é nula.", "assistant", "t", 2),
        Interaction("outside", "A curva não sobe porque a derivada é nula.", "student", "other", 1),
    ])
    query = "qual a inclinação no ponto exato do pico?"
    for _ in range(2):
        decision = select_context(index, query, "t", before_sequence=2)
        assert decision.status == "ready" and decision.evidence_ids == ("source",)
    assert len(encoder.calls[0]) == 2
    assert encoder.calls[1:] == [(query,), (query,)]
    index.add(Interaction("new", "A curva tem máximo local.", "teacher", "t", 3))
    select_context(index, query, "t")
    assert encoder.calls[-2] == ("A curva tem máximo local.",)


def test_identical_semantic_scores_do_not_make_assistant_work_student_evidence():
    for mode in ("vector", "hybrid"):
        index = ContextIndex(Retrieval(mode=mode), Encoder())
        index.add(Interaction("assistant", "A curva não sobe porque a derivada é nula.",
                              "assistant", "t", 1))
        result = select_context(index, "qual a inclinação do pico?", "t")
        assert result.status == "abstain" and not result.evidence_ids


def test_index_limit_rejects_without_inserting_partial_interaction():
    import pytest

    index = ContextIndex(Retrieval(index_chunks=1))
    index.add(Interaction("source", "Derivada nula.", "student", "t", 1))
    with pytest.raises(ValueError, match="budget"):
        index.add(Interaction("extra", "Outro turno.", "teacher", "t", 2))
    assert list(index.entries) == ["source"]


def test_recent_subject_change_prevents_old_semantic_attempt():
    index = ContextIndex(Retrieval(mode="hybrid"), Encoder())
    index.add(Interaction("old", "A curva não sobe porque a derivada é nula.", "student", "t", 1))
    for number in range(2, 103):
        index.add(Interaction(str(number), "O ônibus chegou cedo.", "teacher", "t", number))
    assert select_context(index, "Por que isso acontece?", "t").status == "abstain"
    assert select_context(index, "Qual a inclinação do pico?", "t").status == "abstain"
