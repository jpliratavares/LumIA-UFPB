import asyncio

import pytest

from app.prompts.dok import build_dok_messages
from app.services.dok_service import classify_dok


def classify(text):
    return asyncio.run(classify_dok(text, subject="CALCULO_I"))


def test_dok_level_1_for_recall_definition(monkeypatch):
    monkeypatch.setattr("app.services.dok_service.GROQ_API_KEY", None)
    result = classify("O que e uma derivada?")
    assert result.level == 1
    assert 0.0 <= result.confidence <= 1.0
    assert result.source == "heuristic"


def test_dok_level_2_for_explain_compare(monkeypatch):
    monkeypatch.setattr("app.services.dok_service.GROQ_API_KEY", None)
    assert classify("Explique a diferenca entre limite e derivada").level == 2


def test_fallback_keeps_mixed_recall_and_explanation_at_dok_2(monkeypatch):
    monkeypatch.setattr("app.services.dok_service.GROQ_API_KEY", None)

    result = classify("O que explica a diferenca entre limite e derivada?")

    assert result.level == 2
    assert result.confidence <= 0.5
    assert result.source == "heuristic"


def test_fallback_keeps_comparison_with_identification_at_dok_2(monkeypatch):
    monkeypatch.setattr("app.services.dok_service.GROQ_API_KEY", None)

    result = classify("Compare os metodos e identifique qual converge mais rapido.")

    assert result.level == 2
    assert result.confidence <= 0.5
    assert result.source == "heuristic"


def test_fallback_keeps_identification_with_justification_at_dok_2(monkeypatch):
    monkeypatch.setattr("app.services.dok_service.GROQ_API_KEY", None)

    result = classify("Identifique evidencias e justifique a conclusao.")

    assert result.level == 2
    assert result.confidence <= 0.5
    assert result.source == "heuristic"


def test_fallback_keeps_listing_with_demonstration_at_dok_2(monkeypatch):
    monkeypatch.setattr("app.services.dok_service.GROQ_API_KEY", None)

    result = classify("Liste as solucoes e demonstre que sao unicas.")

    assert result.level == 2
    assert result.confidence <= 0.5
    assert result.source == "heuristic"


def test_fallback_keeps_definition_with_proof_at_dok_2(monkeypatch):
    monkeypatch.setattr("app.services.dok_service.GROQ_API_KEY", None)

    result = classify("Defina continuidade e prove o teorema do valor intermediario.")

    assert result.level == 2
    assert result.confidence <= 0.5
    assert result.source == "heuristic"


@pytest.mark.parametrize("separator", [".", "?", "!", ";", ":", "\n"])
def test_fallback_keeps_multi_sentence_recall_and_action_at_dok_2(monkeypatch, separator):
    monkeypatch.setattr("app.services.dok_service.GROQ_API_KEY", None)

    result = classify(f"Defina continuidade{separator} Apresente o teorema do valor intermediario.")

    assert result.level == 2
    assert result.confidence <= 0.5
    assert result.source == "heuristic"


def test_fallback_keeps_identification_with_derivation_at_dok_2(monkeypatch):
    monkeypatch.setattr("app.services.dok_service.GROQ_API_KEY", None)

    result = classify("Identifique a resposta e derive a formula passo a passo.")

    assert result.level == 2
    assert result.confidence <= 0.5
    assert result.source == "heuristic"


def test_fallback_does_not_promote_justification_keyword_to_dok_3(monkeypatch):
    monkeypatch.setattr("app.services.dok_service.GROQ_API_KEY", None)

    result = classify("Justifique sua resposta sobre limites.")

    assert result.level == 2
    assert result.confidence <= 0.5
    assert result.source == "heuristic"


def test_fallback_never_returns_dok_4_for_design_investigation(monkeypatch):
    monkeypatch.setattr("app.services.dok_service.GROQ_API_KEY", None)
    assert classify("Crie uma investigacao comparando tres metodos numericos").level == 2


def test_fallback_marks_direct_recall_as_dok_1_with_moderate_confidence(monkeypatch):
    monkeypatch.setattr("app.services.dok_service.GROQ_API_KEY", None)

    result = classify("O que e uma derivada?")

    assert result.level == 1
    assert 0.5 <= result.confidence <= 0.7
    assert result.source == "heuristic"


def test_fallback_keeps_recall_question_about_extended_work_noun_at_dok_1(monkeypatch):
    monkeypatch.setattr("app.services.dok_service.GROQ_API_KEY", None)

    result = classify("O que e um projeto de pesquisa?")

    assert result.level == 1
    assert result.confidence == 0.6
    assert result.source == "heuristic"


def test_fallback_keeps_definition_of_extended_work_noun_at_dok_1(monkeypatch):
    monkeypatch.setattr("app.services.dok_service.GROQ_API_KEY", None)

    result = classify("Defina um projeto de pesquisa.")

    assert result.level == 1
    assert result.confidence == 0.6
    assert result.source == "heuristic"


def test_fallback_keeps_explicit_extended_investigation_at_dok_2(monkeypatch):
    monkeypatch.setattr("app.services.dok_service.GROQ_API_KEY", None)

    result = classify(
        "Desenvolva um projeto de investigacao ao longo do semestre comparando tres metodos numericos."
    )

    assert result.level == 2
    assert result.confidence == 0.35
    assert result.source == "heuristic"


def test_fallback_keeps_extended_investigation_with_direct_recall_at_dok_2(monkeypatch):
    monkeypatch.setattr("app.services.dok_service.GROQ_API_KEY", None)

    result = classify("Identifique os dados e desenvolva um projeto de pesquisa ao longo do semestre")

    assert result.level == 2
    assert result.confidence == 0.35
    assert result.source == "heuristic"


def test_fallback_never_returns_dok_4(monkeypatch):
    monkeypatch.setattr("app.services.dok_service.GROQ_API_KEY", None)

    result = classify("Desenvolva um projeto de investigacao ao longo do semestre comparando tres metodos.")

    assert result.level == 2
    assert result.confidence == 0.35
    assert result.source == "heuristic"
    assert result.prompt_version is None
    assert result.classifier_model is None


def test_fallback_does_not_promote_analysis_keyword_to_dok_3(monkeypatch):
    monkeypatch.setattr("app.services.dok_service.GROQ_API_KEY", None)

    result = classify("Analise os limites.")

    assert result.level == 2
    assert result.confidence == 0.35
    assert result.source == "heuristic"


def test_fallback_does_not_promote_evaluation_keyword_to_dok_3(monkeypatch):
    monkeypatch.setattr("app.services.dok_service.GROQ_API_KEY", None)

    result = classify("Avalie os limites.")

    assert result.level == 2
    assert result.confidence == 0.35
    assert result.source == "heuristic"


def test_dok_prompt_classifies_cognitive_load_instead_of_keywords():
    system_prompt = build_dok_messages("Analise a situacao.")[0]["content"].lower()

    assert "numero de etapas cognitivas" in system_prompt
    assert "recordacao direta" in system_prompt
    assert "procedimento conhecido" in system_prompt
    assert "justificativa, evidencia ou raciocinio estrategico" in system_prompt
    assert "planejamento ou sintese" in system_prompt
    assert "investigacao estendida" in system_prompt
    assert "nao use palavras-chave isoladas" in system_prompt


class FakeClient:
    pass


def test_dok_uses_groq_json_when_available(monkeypatch):
    async def fake_call(client, messages, temperature=0.1, max_tokens=120):
        return '{"level": 3, "confidence": 0.91, "rationale": "analise"}'

    monkeypatch.setattr("app.services.dok_service.GROQ_API_KEY", "key")
    monkeypatch.setattr("app.services.dok_service._get_groq_client", lambda: FakeClient())
    monkeypatch.setattr("app.services.dok_service._call_groq", fake_call)

    result = asyncio.run(classify_dok("Analise o grafico"))

    assert result.level == 3
    assert result.confidence == 0.91
    assert result.source == "groq"


def test_dok_result_contains_methodology_prompt_and_model_for_groq(monkeypatch):
    async def fake_call(client, messages, temperature=0.1, max_tokens=120):
        return '{"level": 3, "confidence": 0.91, "rationale": "analise"}'

    monkeypatch.setattr("app.services.dok_service.GROQ_API_KEY", "key")
    monkeypatch.setattr("app.services.dok_service.GROQ_MODEL", "llama-test")
    monkeypatch.setattr("app.services.dok_service._get_groq_client", lambda: object())
    monkeypatch.setattr("app.services.dok_service._call_groq", fake_call)

    result = asyncio.run(classify_dok("Analise o grafico"))

    assert result.source == "groq"
    assert result.methodology_version == "webb_dok_cognitive_load_v1"
    assert result.prompt_version == "dok_prompt_v1"
    assert result.classifier_model == "llama-test"
    assert result.rationale == "analise"
