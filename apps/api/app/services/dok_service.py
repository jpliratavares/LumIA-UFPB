"""Depth of Knowledge classification with a local deterministic fallback."""
from dataclasses import dataclass
import json
import unicodedata

from app.config import GROQ_API_KEY
from app.prompts.dok import build_dok_messages
from app.services.llm_service import _call_groq, _get_groq_client


@dataclass(frozen=True)
class DOKClassification:
    level: int
    confidence: float
    rationale: str
    source: str


def _normalize_text(value: str) -> str:
    normalized = "".join(
        char
        for char in unicodedata.normalize("NFKD", value.lower())
        if not unicodedata.combining(char)
    )
    return " ".join("".join(char if char.isalnum() else " " for char in normalized).split())


def _heuristic_classify(question: str) -> DOKClassification:
    text = _normalize_text(question)
    stripped_question = question.strip()
    has_clause_boundary = any(
        separator in stripped_question[:-1]
        for separator in (".", ";", ":", "?", "!", "\n")
    )
    direct_recall_markers = ("o que e", "o que sao", "defina", "liste", "identifique")
    non_recall_markers = (
        "explique", "explica", "diferenca", "compare", "comparar", "justifique",
        "justificativa", "evidencia", "evidencias", "conclusao", "converge",
        "metodo", "metodos", "porque", "como", "aplique", "calcule", "resolva",
        "analise", "avalie", "relacione", "demonstre", "demonstracao", "prove",
        "prova", "derive", "derivacao", "procedimento", "passo", "estrategia",
        "planeje", "planejamento", "sintese", "investigue", "investigacao",
    )
    long_horizon_markers = ("projeto", "investigacao", "ao longo", "planeje", "desenvolva")
    task_action_markers = ("crie", "desenvolva", "investigue", "planeje")
    extended_work_markers = ("semestre", "varias etapas", "comparando tres", "pesquisa", "plano")

    if (
        any(marker in text for marker in long_horizon_markers)
        and any(marker in text for marker in task_action_markers)
        and any(marker in text for marker in extended_work_markers)
    ):
        return DOKClassification(4, 0.6, "Pergunta de investigacao estendida claramente identificada pelo fallback.", "heuristic")

    recall_marker = next(
        (marker for marker in direct_recall_markers if text.startswith(f"{marker} ")),
        None,
    )
    recall_subject = text.removeprefix(recall_marker).strip() if recall_marker else ""
    recall_words = set(recall_subject.split())
    is_clear_recall_only = (
        recall_marker is not None
        and bool(recall_subject)
        and not has_clause_boundary
        and not recall_words.intersection(non_recall_markers)
        and not recall_words.intersection(("e", "ou", "tambem"))
        and recall_subject not in ("a resposta", "a solucao", "isso", "isto")
    )
    if is_clear_recall_only:
        return DOKClassification(1, 0.6, "Pergunta de recordacao direta claramente identificada pelo fallback.", "heuristic")

    return DOKClassification(2, 0.35, "Fallback incerto; sem evidencia suficiente para um nivel mais extremo.", "heuristic")


async def classify_dok(
    question: str,
    subject: str | None = None,
    client=None,
) -> DOKClassification:
    if not GROQ_API_KEY:
        return _heuristic_classify(question)

    try:
        resolved_client = client or _get_groq_client()
        if resolved_client is None:
            raise RuntimeError("Groq client is unavailable")
        response = await _call_groq(
            resolved_client,
            build_dok_messages(question, subject),
            temperature=0.1,
            max_tokens=120,
        )
        payload = json.loads(response)
        level = payload["level"]
        confidence = payload["confidence"]
        rationale = payload["rationale"]
        if isinstance(level, bool) or not isinstance(level, int) or level not in (1, 2, 3, 4):
            raise ValueError("Invalid DOK level")
        if isinstance(confidence, bool) or not isinstance(confidence, (int, float)):
            raise ValueError("Invalid DOK confidence")
        if not 0.0 <= float(confidence) <= 1.0 or not isinstance(rationale, str):
            raise ValueError("Invalid DOK payload")
        return DOKClassification(level, float(confidence), rationale, "groq")
    except Exception:
        return _heuristic_classify(question)
