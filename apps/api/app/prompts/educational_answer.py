"""Prompts for material-grounded educational answers."""


def build_educational_answer_messages(
    question: str,
    history_block: str,
    subject_label: str,
    *,
    quick_mode: bool = False,
    context_block: str = "",
    chunk_hint: str = "",
) -> list[dict[str, str]]:
    if quick_mode:
        user_content = f"""
Disciplina selecionada: {subject_label}
Mensagem do usuario: {question}

Historico recente:
{history_block}

Responda em portugues brasileiro. Seja cordial e breve.
"""
        system_content = (
            "Você é o LumIA, assistente acadêmico da UFPB. "
            "O usuário enviou uma saudação ou mensagem que não requer busca nos materiais. "
            "Responda de forma cordial e convide-o a fazer uma pergunta sobre o conteúdo da disciplina. "
            "Mantenha-se no escopo: você ajuda com dúvidas sobre os materiais das disciplinas."
        )
    else:
        user_content = f"""
Disciplina selecionada: {subject_label}
Pergunta do usuario: {question}
{chunk_hint}
Contexto recuperado:
{context_block if context_block else 'Nenhum contexto encontrado.'}

Historico recente:
{history_block}

Responda em portugues brasileiro. Seja direto e cordial.
"""
        system_content = (
            "Você é o LumIA, assistente acadêmico da UFPB. "
            "Responda APENAS usando o contexto fornecido dos materiais da disciplina. "
            "Nunca invente informações ou responda sobre assuntos fora dos materiais. "
            "Se não houver contexto suficiente, diga que a pergunta está fora do escopo "
            "e peça uma pergunta relacionada aos materiais da disciplina."
        )

    subject_instruction = (
        f"A conversa atual esta dentro da disciplina: {subject_label}. "
        "Use esse dado como contexto obrigatorio. "
        "Se o usuario disser apenas um tema, interprete-o dentro dessa disciplina; "
        "nao pergunte qual e a area ou disciplina. "
    )
    return [
        {"role": "system", "content": subject_instruction + system_content},
        {"role": "user", "content": user_content},
    ]
