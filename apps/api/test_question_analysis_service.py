import asyncio

from app.services.dok_service import DOKClassification
from app.services.question_analysis_service import analyze_question


def test_question_analysis_returns_dok_semantics_and_stage_metadata(monkeypatch):
    async def fake_dok(message, subject=None, history=None):
        return DOKClassification(
            level=1,
            confidence=0.6,
            rationale="recall",
            source="heuristic",
            methodology_version="webb_dok_cognitive_load_v1",
            prompt_version=None,
            classifier_model=None,
        )

    async def fake_prompt(message, subject=None):
        return "quick", message

    monkeypatch.setattr("app.services.question_analysis_service.classify_dok", fake_dok)
    monkeypatch.setattr("app.services.question_analysis_service.classify_prompt", fake_prompt)
    monkeypatch.setattr("app.services.question_analysis_service.categorize_question", lambda message: "Definicao")

    result = asyncio.run(analyze_question("O que e derivada?", "CALCULO_I", []))

    assert result.dok.level == 1
    assert result.semantics.kind == "academic"
    assert result.prompt_type == "quick"
    assert result.classifier_metadata["dok_source"] == "heuristic"
    assert "dok_classification" in result.processing_times
    assert result.stage_statuses["dok_classification"] == "success"
