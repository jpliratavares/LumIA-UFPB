from dataclasses import dataclass
import re
import unicodedata


_OPERATIONAL_MARKERS = (
    "oi",
    "ola",
    "bom dia",
    "boa tarde",
    "boa noite",
    "tudo bem",
    "obrigado",
    "obrigada",
    "login",
    "acesso",
    "acessar",
    "upload",
    "material",
    "token",
    "conta",
    "perfil",
    "interface",
    "tela",
    "horario",
    "agenda",
    "nota",
    "prazo",
    "matricula",
)

_ACADEMIC_MARKERS = (
    "o que e",
    "como funciona",
    "qual a relacao",
    "definicao",
    "explique",
    "explica",
    "resolver",
    "resolva",
    "calcule",
    "calcular",
    "compare",
    "comparar",
    "analise",
    "analisar",
    "exercicio",
    "questao",
    "teorema",
    "derivada",
    "funcao",
    "funcoes",
    "programacao",
    "python",
    "poo",
)


@dataclass(frozen=True)
class InteractionSemantics:
    kind: str
    confidence: float
    reason: str
    learning_eligible: bool


def _normalize(value: str) -> str:
    normalized = unicodedata.normalize("NFKD", value)
    without_accents = "".join(
        character for character in normalized if not unicodedata.combining(character)
    )
    return re.sub(r"\s+", " ", without_accents.lower()).strip()


def _contains_marker(message: str, markers: tuple[str, ...]) -> str | None:
    padded_message = f" {message} "
    for marker in markers:
        if " " in marker:
            if f" {marker} " in padded_message:
                return marker
            continue
        if re.search(rf"(?<![a-z0-9]){re.escape(marker)}(?![a-z0-9])", message):
            return marker
    return None


def classify_interaction_semantics(
    message: str,
    subject: str | None = None,
    recent_messages: list[dict] | None = None,
    answer_strategy: str | None = None,
) -> InteractionSemantics:
    """Classify learning eligibility independently from answer-routing strategy."""
    del recent_messages, answer_strategy

    normalized_message = _normalize(message)
    academic_marker = _contains_marker(normalized_message, _ACADEMIC_MARKERS)
    if academic_marker:
        return InteractionSemantics(
            kind="academic",
            confidence=0.8,
            reason=f"academic marker: {academic_marker}",
            learning_eligible=True,
        )

    operational_marker = _contains_marker(normalized_message, _OPERATIONAL_MARKERS)
    if operational_marker:
        return InteractionSemantics(
            kind="operational",
            confidence=0.8,
            reason=f"operational marker: {operational_marker}",
            learning_eligible=False,
        )

    return InteractionSemantics(
        kind="operational",
        confidence=0.4,
        reason="ambiguous message defaults to operational",
        learning_eligible=False,
    )
