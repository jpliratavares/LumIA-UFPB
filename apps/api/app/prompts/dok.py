"""Prompts for Depth of Knowledge classification."""


def build_dok_messages(question: str, subject: str | None = None) -> list[dict[str, str]]:
    subject_label = (subject or "disciplina atual").replace("_", " ").strip()
    return [
        {
            "role": "system",
            "content": (
                "Classifique a pergunta do estudante pela Depth of Knowledge (DOK). "
                "Retorne APENAS JSON valido: "
                '{"level": 1, "confidence": 0.0, "rationale": "texto"}. '
                "Use nivel 1 para recordar ou definir; nivel 2 para aplicar habilidades ou explicar; "
                "nivel 3 para raciocinio estrategico, analise ou justificativa; "
                "nivel 4 para investigacao, sintese ou criacao estendida. "
                "confidence deve ser um numero entre 0 e 1."
            ),
        },
        {
            "role": "user",
            "content": f"Disciplina: {subject_label}\nPergunta: {question}",
        },
    ]
