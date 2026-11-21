"""Regression tests for the experimental pre-DOK guardrail."""
import json

import pytest

from dok_lab.context_guardrail import (
    ContextIndex, Interaction, classifier_input, select_context,
)

def item(identifier, text, role="student", seq=1, thread="calculus", dependencies=()):
    return Interaction(identifier, text, role, thread, seq, dependencies)

def test_elliptical_question_without_context_abstains():
    result = select_context(ContextIndex(), "Por que isso acontece?", "calculus")
    assert result.status == "abstain"
    with pytest.raises(ValueError, match="blocked"):
        classifier_input("Por que isso acontece?", result)

def test_student_evidence_is_not_assistant_evidence():
    index = ContextIndex()
    index.add(item("ai1", "Eu testei hipóteses e comparei algoritmos.", "assistant"))
    result = select_context(index, "Por que isso acontece?", "calculus")
    assert not result.evidence_ids
    assert result.status == "abstain"

def test_preserves_student_authorship_and_time_order():
    index = ContextIndex()
    index.extend([
        item("s1", "Tentei resolver o problema por substituição.", seq=1),
        item("a1", "Confira a segunda equação.", "assistant", 2, dependencies=("s1",)),
        item("s2", "Eu testei outra hipótese e o resultado mudou.", seq=3),
    ])
    result = select_context(index, "Por que isso acontece?", "calculus", max_chunks=3)
    assert result.status == "ready"
    assert result.evidence_ids
    assert result.selected_ids == tuple(sorted(result.selected_ids, key=lambda x:index.entries[x].sequence))
    assert "[s2|student|calculus]" in result.context
    text = classifier_input("Por que isso acontece?", result)
    assert "Eu testei outra hipótese" in text
    payload = json.loads(text)
    assistant = next(turn for turn in payload["history"] if turn["role"] == "assistant")
    assert assistant["text"] == "Confira a segunda equação."
    assert assistant["kind"] == "information"
    assert assistant["depends_on"] == [1]
    assert all("Confira" not in span for evidence in payload["student_evidence"]
               for span in evidence["spans"])

def test_reranker_only_receives_shortlist_and_cannot_inject_ids():
    index = ContextIndex()
    index.extend([item(f"s{i}", f"Mensagem número {i} sobre limite", seq=i) for i in range(6)])
    seen = []
    def rerank(query, candidates):
        seen.extend(e.id for e in candidates)
        return [e.id for e in reversed(candidates)]
    result = select_context(index, "Explique limite", "calculus", top_k=2, max_chunks=2, rerank=rerank)
    assert len(seen) == 2
    assert result.ranked_ids == ("s4", "s5")

    with pytest.raises(ValueError, match="unknown"):
        select_context(index, "Explique limite", "calculus", rerank=lambda q, c: ["wrong"])

def test_separate_threads_and_delegation_do_not_create_dok4():
    index = ContextIndex()
    index.add(item("other", "Eu testei hipóteses.", thread="physics"))
    result = select_context(index, "Planeje uma pesquisa.", "calculus")
    assert result.delegation_detected
    assert result.status == "abstain"
    assert result.reason == "delegation_detected"
    assert not result.evidence_ids
    assert "DOK" not in str(result)
    assert "other" not in result.selected_ids

def test_short_context_budget_blocks_evidence_not_silently_truncates():
    index = ContextIndex()
    index.add(item("s1", "Eu testei a hipótese em vários conjuntos.", seq=1))
    result = select_context(index, "Por que isso acontece?", "calculus", max_chars=8)
    assert result.status == "abstain"
    assert result.context == ""

def test_incremental_index_rejects_duplicate_and_unknown_role():
    index = ContextIndex()
    index.add(item("s1", "Testei uma hipótese"))
    with pytest.raises(ValueError, match="Duplicate"):
        index.add(item("s1", "Outra mensagem"))
    with pytest.raises(ValueError, match="role"):
        index.add(item("bad", "texto", role="system"))

def test_delegation_is_blocked_even_with_prior_or_current_attempt():
    index = ContextIndex()
    index.add(item("s1", "Testei a hipótese sobre derivadas e obtive outro resultado."))
    for question in (
        "Planeje uma pesquisa sobre derivadas.",
        "Testei três hipóteses. Faça toda a pesquisa para mim.",
        "Você pode resolver esse exercício por mim?",
    ):
        decision = select_context(index, question, "calculus")
        assert decision.delegation_detected and decision.status == "abstain"


def test_long_turn_is_chunked_and_keeps_origin():
    index = ContextIndex()
    index.add(item("source", "Introdução genérica. " * 100 + "Calculei a derivada pela regra da cadeia."))
    decision = select_context(index, "derivada regra cadeia", "calculus", max_chunks=1, max_chars=530)
    assert decision.evidence_ids == ()
    assert decision.status == "abstain"
    assert "Calculei a derivada" in decision.context
    assert len(decision.context) <= 530


def test_missing_dependency_does_not_appear_as_resolved():
    index = ContextIndex()
    index.add(item("anchor", "Testei duas hipóteses.", dependencies=("missing",)))
    decision = select_context(index, "Por que isso acontece?", "calculus")
    assert decision.status == "abstain"
    assert decision.selected_ids == ()


def test_dependency_bundle_is_atomic_and_excludes_future():
    index = ContextIndex()
    index.extend([
        item("source", "Calculei a derivada pela regra da cadeia."),
        item("middle", "Veja a variável interna.", "assistant", 2, dependencies=("source",)),
        item("anchor", "A função externa é quadrática.", "assistant", 3, dependencies=("middle",)),
        item("future", "Concluí a solução.", seq=4),
    ])
    query = "Por que isso acontece?"
    selected = select_context(index, query, "calculus", max_chunks=3, before_sequence=4)
    assert selected.selected_ids == ("source", "middle", "anchor")
    assert selected.evidence_ids == ("source",)
    assert selected.status == "ready"
    assert select_context(index, query, "calculus", max_chunks=2, before_sequence=4).status == "abstain"


@pytest.mark.parametrize("text", ['"Testei a hipótese"', "Nunca testei a hipótese", "Qual foi o erro?"])
def test_mentions_are_not_evidence(text):
    index = ContextIndex()
    index.add(item("source", text))
    assert select_context(index, "Por que isso acontece?", "calculus").status == "abstain"


def test_unlinked_old_attempt_cannot_resolve_latest_reference():
    index = ContextIndex()
    index.extend([
        item("old", "Testei a hipótese sobre matrizes."),
        item("latest", "A fotossíntese consome gás carbônico.", "assistant", 2),
    ])
    assert select_context(index, "Por que isso acontece?", "calculus").status == "abstain"


def test_self_contained_prompt_requires_a_student_attempt():
    query = "Qual é a derivada de uma função quadrática?"
    assert select_context(ContextIndex(), query, "calculus").status == "abstain"
    attempt = "Calculei a derivada de uma função quadrática pela regra da potência."
    assert select_context(ContextIndex(), attempt, "calculus").status == "ready"
