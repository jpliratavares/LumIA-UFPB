"""Prompts for Depth of Knowledge classification."""

DOK_PROMPT_VERSION = "dok_prompt_v1"


def build_dok_messages(question: str, subject: str | None = None, history: list[dict] | None = None) -> list[dict[str, str]]:
    subject_label = (subject or "disciplina atual").replace("_", " ").strip()
    # Limit size and exclude the current question (already included separately).
    prior = (history or [])[:-1]
    selected = [item for item in prior if item.get("role") in ("user", "assistant")][-6:]
    context = "\n".join(
        f"{item['role']}: {str(item.get('content', ''))[:500]}" for item in selected
    )[:2400]
    return [
        {
            "role": "system",
            "content": (
                "Classifique a pergunta do estudante pela Depth of Knowledge (DOK). "
                f"Versao do prompt: {DOK_PROMPT_VERSION}. "
                "Retorne APENAS JSON valido: "
                '{"level": 1, "confidence": 0.0, "rationale": "texto"}. '
                "Avalie o numero de etapas cognitivas requeridas, se a resposta exige recordacao direta, "
                "se o estudante deve aplicar um procedimento conhecido, se exige justificativa, evidencia "
                "ou raciocinio estrategico, se exige planejamento ou sintese e se implica investigacao estendida. "
                "Use nivel 1 apenas para recordacao ou definicao direta; nivel 2 para aplicar habilidades ou explicar; "
                "nivel 3 para raciocinio estrategico, analise ou justificativa; "
                "nivel 4 apenas para projeto, investigacao ou planejamento estendido. "
                "Nao use palavras-chave isoladas como atalho: classifique pela carga cognitiva da tarefa. "
                "confidence deve ser um numero entre 0 e 1. "
                "O historico e contexto, nao prova de competencia; classifique a demanda da pergunta atual."
            ),
        },
        {
            "role": "user",
            "content": f"Disciplina: {subject_label}\nHistorico relevante: {context or 'nenhum'}\nPergunta atual: {question}",
        },
    ]
