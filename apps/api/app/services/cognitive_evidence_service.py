"""Conservative, auditable educational evidence and tutoring-intent analysis.

This v1 rule-based baseline is deliberately NOT a validated competency classifier.
It preserves contextual value without equating a solve request to low proficiency.
"""
from dataclasses import dataclass
import re
import unicodedata


@dataclass(frozen=True)
class EvidenceAssessment:
    intent: str
    sufficiency: str
    rationale: str
    strategy: str
    version: str = "evidence_rules_v1"


def _norm(text: str) -> str:
    text = "".join(c for c in unicodedata.normalize("NFKD", text.lower())
                   if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", text).strip()


def assess_evidence(message: str, history: list[dict] | None = None) -> EvidenceAssessment:
    text = _norm(message)
    # Use only previous student messages, never treat generated assistant text as
    # a demonstration of student knowledge.
    previous = [
        _norm(str(item.get("content", "")))
        for item in (history or [])[:-1]
        if item.get("role") == "user"
    ][-4:]
    attempt = bool(re.search(
        r"\b(tentei|calculei|encontrei|obtive|cheguei|fiz|meu raciocinio|meu codigo|"
        r"minha solucao|minha resposta|onde errei|eu somei|eu subtrai)\b", text
    ))
    asks_solution = bool(re.search(
        r"\b(resolva|resolva-me|calcule|responda|qual (e|seria) (o resultado|a resposta)|"
        r"quanto (e|da))\b", text
    ))
    asks_explanation = bool(re.search(
        r"\b(por que|porque|nao entendi|explique|explica|como funciona|"
        r"qual a diferenca)\b", text
    ))
    if attempt:
        return EvidenceAssessment("attempt_review", "partial_evidence",
                                  "Tentativa ou passo declarado; conferir os passos antes de inferir dominio.",
                                  "feedback_on_attempt")
    if asks_explanation:
        return EvidenceAssessment("concept_explanation", "declared_difficulty",
                                  "Dificuldade ou pedido conceitual declarado, nao prova de falta de dominio.",
                                  "conceptual_explanation")
    if asks_solution:
        has_prior_attempt = any(re.search(r"\b(tentei|calculei|encontrei|obtive|cheguei)\b", p) for p in previous)
        if has_prior_attempt:
            return EvidenceAssessment("solve_request", "context_dependent",
                                      "Ha tentativa anterior; recuperar contexto antes de avaliar evidencia.",
                                      "guided_steps")
        return EvidenceAssessment("solve_request", "insufficient",
                                  "Pedido de solucao sem raciocinio do estudante observavel.",
                                  "analogous_example")
    return EvidenceAssessment("other_academic", "undetermined",
                              "Sem manifestacao de raciocinio suficiente para inferir dominio.",
                              "clarify_or_explain")


def instructional_guidance(assessment: EvidenceAssessment) -> str:
    if assessment.strategy == "analogous_example":
        return ("Para pedidos de resolver sem tentativa, priorize ensinar o metodo com um "
                "exemplo analogo de valores distintos e convide o estudante a aplicar "
                "o procedimento. Nao revele de imediato o resultado do item original. "
                "Evite abstracoes desnecessarias. Se houver bloqueio persistente, ofereca "
                "ajuda progressiva, inclusive demonstracao quando pedagogicamente adequada.")
    if assessment.strategy == "feedback_on_attempt":
        return ("Analise a tentativa do estudante e explique o primeiro passo incorreto; "
                "demonstre como corrigi-lo sem atribuir erro a etapas nao apresentadas.")
    if assessment.strategy == "guided_steps":
        return ("Recupere a tentativa anterior e ofereca a proxima pista ou passo guiado.")
    return ("Explique o conceito com clareza e exemplos apropriados; nao confunda a "
            "pergunta com prova de dominio ou de desconhecimento.")
