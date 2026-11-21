"""Regression tests for the experimental pre-DOK guardrail."""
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
    assert "[s2|student|calculus]" in classifier_input("Por que isso acontece?", result)

def test_reranker_only_receives_shortlist_and_cannot_inject_ids():
    index = ContextIndex()
    index.extend([item(f"s{i}", f"Mensagem número {i} sobre limite", seq=i) for i in range(6)])
    seen = []
    def rerank(query, candidates):
        seen.extend(e.id for e in candidates)
        return [e.id for e in reversed(candidates)]
    result = select_context(index, "Explique limite", "calculus", top_k=2, max_chunks=2, rerank=rerank)
    assert len(seen) == 2
    assert result.ranked_ids == tuple(reversed(seen))

    with pytest.raises(ValueError, match="unknown"):
        select_context(index, "Explique limite", "calculus", rerank=lambda q, c: ["wrong"])

def test_separate_threads_and_delegation_do_not_create_dok4():
    index = ContextIndex()
    index.add(item("other", "Eu testei hipóteses.", thread="physics"))
    result = select_context(index, "Planeje uma pesquisa.", "calculus")
    assert result.delegation_detected
    assert result.status == "abstain"
    assert result.reason == "delegation_without_student_evidence"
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
