"""Question analysis orchestration for chat messages."""
import logging
import time
from dataclasses import dataclass

from app.services.analytics_service import categorize_question
from app.services.cognitive_evidence_service import assess_evidence, EvidenceAssessment
from app.services.context_reranker import select_dok_history
from app.services.dok_service import DOKClassification, classify_dok
from app.services.interaction_semantics_service import (
    InteractionSemantics,
    classify_interaction_semantics,
)
from app.services.llm_service import classify_prompt

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class QuestionAnalysis:
    dok: DOKClassification
    evidence: EvidenceAssessment
    theme: str | None
    prompt_type: str
    expanded_query: str
    semantics: InteractionSemantics
    processing_times: dict[str, float]
    classifier_metadata: dict
    stage_statuses: dict


async def analyze_question(
    message: str,
    subject: str | None,
    history: list[dict],
) -> QuestionAnalysis:
    processing_times: dict[str, float] = {}
    stage_statuses: dict = {}

    dok_started_at = time.perf_counter()
    evidence = assess_evidence(message, history)
    selected_history, context_source = await select_dok_history(message, history)
    dok = await classify_dok(message, subject=subject, history=[*selected_history, {"role": "user", "content": message}])
    processing_times["dok_classification"] = time.perf_counter() - dok_started_at
    stage_statuses["dok_classification"] = "success"

    try:
        theme = categorize_question(message)
        stage_statuses["question_theme"] = "success"
    except Exception as exc:
        logger.warning("Falha ao categorizar pergunta: %s", exc)
        theme = message[:80]
        stage_statuses["question_theme"] = "fallback"

    prompt_started_at = time.perf_counter()
    prompt_type, expanded_query = await classify_prompt(message, subject=subject)
    processing_times["prompt_classification"] = time.perf_counter() - prompt_started_at
    stage_statuses["prompt_classification"] = "success"

    semantics_started_at = time.perf_counter()
    semantics = classify_interaction_semantics(
        message,
        subject=subject,
        recent_messages=history,
        answer_strategy=prompt_type,
    )
    processing_times["interaction_semantics"] = time.perf_counter() - semantics_started_at
    stage_statuses["interaction_semantics"] = "success"

    return QuestionAnalysis(
        dok=dok,
        evidence=evidence,
        theme=theme,
        prompt_type=prompt_type,
        expanded_query=expanded_query,
        semantics=semantics,
        processing_times=processing_times,
        classifier_metadata={
            "dok_source": dok.source,
            "dok_methodology_version": dok.methodology_version,
            "dok_prompt_version": dok.prompt_version,
            "dok_classifier_model": dok.classifier_model,
            "dok_provider": "Groq" if dok.source == "groq" else ("Fallback" if dok.source == "heuristic" else dok.source),
            "dok_temperature": 0.1 if dok.source == "groq" else None,
            "prompt_type": prompt_type,
            "evidence_intent": evidence.intent,
            "evidence_sufficiency": evidence.sufficiency,
            "evidence_rationale": evidence.rationale,
            "pedagogical_strategy": evidence.strategy,
            "evidence_version": evidence.version,
            "dok_context_source": context_source,
            "dok_context_messages": len(selected_history),
            "interaction_type": semantics.kind,
        },
        stage_statuses=stage_statuses,
    )
