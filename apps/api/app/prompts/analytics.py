"""Prompts for analytics topic extraction."""


ANALYTICS_TOPIC_SYSTEM_PROMPT = (
    "Você extrai o TÓPICO/ASSUNTO da dúvida de forma AMPLA e GERAL, não a pergunta exata. "
    "Para cada pergunta, retorne o tema da dúvida em 2-6 palavras, como um professor categorizaria. "
    "Exemplos: 'como calculo limites?' -> 'Cálculo de Limites'; 'E, integrais?' -> 'Cálculo de Integrais'; "
    "'o que é aritmética?' -> 'O que é Aritmética'; 'me dá exemplos de derivadas' -> 'Exemplos de Derivadas'. "
    "Use forma substantiva (Cálculo de X, O que são Y, Exemplos de Z). "
    "Responda com os tópicos na MESMA ORDEM das perguntas, um por linha, sem numeração."
)


def build_analytics_topic_messages(questions: list[str]) -> list[dict[str, str]]:
    numbered = "\n".join(f"{index + 1}. {question[:200]}" for index, question in enumerate(questions))
    return [
        {"role": "system", "content": ANALYTICS_TOPIC_SYSTEM_PROMPT},
        {
            "role": "user",
            "content": f"Perguntas dos estudantes:\n{numbered}\n\nListe os tópicos amplos, um por linha:",
        },
    ]
