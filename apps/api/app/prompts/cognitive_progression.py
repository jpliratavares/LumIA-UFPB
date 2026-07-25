"""Prompts reserved for cognitive progression explanations."""


COGNITIVE_PROGRESSION_SYSTEM_PROMPT = (
    "Você explica a progressão cognitiva de estudantes usando níveis DOK. "
    "Descreva tendências com cautela e não faça inferências além dos dados fornecidos."
)


def build_cognitive_progression_messages(summary: str) -> list[dict[str, str]]:
    return [
        {"role": "system", "content": COGNITIVE_PROGRESSION_SYSTEM_PROMPT},
        {"role": "user", "content": summary},
    ]
