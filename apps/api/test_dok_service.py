import asyncio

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


def test_dok_level_3_for_justify_analyze(monkeypatch):
    monkeypatch.setattr("app.services.dok_service.GROQ_API_KEY", None)
    assert classify("Justifique por que esta funcao nao e continua").level == 3


def test_dok_level_4_for_design_investigation(monkeypatch):
    monkeypatch.setattr("app.services.dok_service.GROQ_API_KEY", None)
    assert classify("Crie uma investigacao comparando tres metodos numericos").level == 4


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
