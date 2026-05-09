"""Sugestoes de intervencao pedagogica e feedback do professor."""
from __future__ import annotations

import json
import re
import unicodedata
from datetime import datetime
from typing import Any, Dict, List, Tuple

from app.config import DATA_DIR
import faiss
from sentence_transformers import SentenceTransformer

MODEL_NAME = "all-MiniLM-L6-v2"
EMBEDDING_SIZE = 384

_model: SentenceTransformer | None = None
_index = faiss.IndexFlatL2(EMBEDDING_SIZE)
_indexed_data: List[str] = []


def _get_model() -> SentenceTransformer:
    global _model
    if _model is None:
        _model = SentenceTransformer(MODEL_NAME)
    return _model


def add_to_index(data: List[str]) -> None:
    """Adiciona textos ao indice FAISS usado como apoio contextual."""
    if not data:
        return
    embeddings = _get_model().encode(data)
    _index.add(embeddings)
    _indexed_data.extend(data)


def retrieve_context(query: str, top_k: int = 5) -> List[str]:
    """Recupera textos previamente indexados, sem falhar quando o indice esta vazio."""
    if not query.strip() or not _indexed_data:
        return []
    query_embedding = _get_model().encode([query])
    _, indices = _index.search(query_embedding, min(top_k, len(_indexed_data)))
    return [_indexed_data[i] for i in indices[0] if 0 <= i < len(_indexed_data)]

INTERVENTION_FEEDBACK_FILE = DATA_DIR / "_indices" / "intervention_feedback.json"


def _normalize_text(text: str) -> str:
    base = unicodedata.normalize("NFD", (text or "").lower())
    base = "".join(ch for ch in base if unicodedata.category(ch) != "Mn")
    base = re.sub(r"[^a-z0-9\s]", " ", base)
    return re.sub(r"\s+", " ", base).strip()


def _slugify(text: str) -> str:
    normalized = _normalize_text(text)
    return re.sub(r"\s+", "-", normalized)[:80] or "tema"


def _priority_from_count(count: int, total_questions: int) -> str:
    if total_questions <= 0:
        return "media"
    ratio = count / total_questions
    if ratio >= 0.2 or count >= 12:
        return "alta"
    if ratio >= 0.08 or count >= 5:
        return "media"
    return "baixa"


def _resource_templates(subject: str, topic: str, category_label: str) -> List[Dict[str, str]]:
    topic_safe = topic or "tema da disciplina"
    subject_safe = subject.replace("_", " ")
    query = topic_safe.replace(" ", "+")
    subject_query = subject_safe.replace(" ", "+")

    return [
        {
            "type": "video",
            "title": f"Video-aula sugerida: {topic_safe}",
            "description": "Busca pronta no YouTube para selecionar uma aula curta e objetiva.",
            "url": f"https://www.youtube.com/results?search_query={subject_query}+{query}",
            "content": "",
        },
        {
            "type": "pdf",
            "title": f"PDF mastigado de {topic_safe}",
            "description": "Roteiro pronto para gerar um PDF de reforco em 1 pagina.",
            "url": "",
            "content": (
                f"Titulo: Revisao rapida - {topic_safe}\n"
                "1) Definicao curta\n"
                "2) Regra/principio central\n"
                "3) Exemplo resolvido passo a passo\n"
                "4) Erros comuns\n"
                "5) Checklist final de estudo\n"
                f"Categoria alvo: {category_label}"
            ),
        },
        {
            "type": "exercises",
            "title": f"Lista guiada de exercicios: {topic_safe}",
            "description": "Sequencia curta (facil -> medio -> aplicacao) para reduzir duvidas recorrentes.",
            "url": "",
            "content": (
                "Bloco A (2 questoes): consolidar conceito\n"
                "Bloco B (3 questoes): pratica padrao\n"
                "Bloco C (2 questoes): variacoes e pegadinhas\n"
                "Fechamento: 1 mini quiz em sala de 5 minutos"
            ),
        },
    ]


DOCUMENT_INTERVENTION_LIBRARY: Dict[str, Dict[str, Any]] = {
    "conceptual_simple": {
        "situation": "Duvida conceitual simples",
        "title": "aprendizagem ativa com explicacao guiada",
        "evidence": (
            "Freeman et al. sustentam active learning para desempenho e inventarios conceituais; "
            "Ribeiro et al. indicam Peer Instruction para conteudos conceituais."
        ),
        "evidence_strength": "alta",
        "steps": [
            "explicacao breve",
            "analogia ou exemplo simples",
            "pergunta diagnostica curta",
            "verificacao em palavras proprias",
        ],
        "resource": {
            "type": "active_learning_script",
            "title": "Roteiro: explicacao ativa + pergunta guiada",
            "description": "Estrutura para tratar uma duvida conceitual sem entregar apenas uma resposta direta.",
            "url": "",
            "content": (
                "1) Explique o conceito em ate 3 frases\n"
                "2) Use uma analogia ou exemplo proximo\n"
                "3) Aplique uma pergunta diagnostica curta\n"
                "4) Peca que a turma diferencie esse conceito de outro semelhante"
            ),
        },
    },
    "partial_understanding": {
        "situation": "Duvida conceitual com compreensao parcial",
        "title": "Peer Instruction adaptada",
        "evidence": (
            "Ribeiro et al. descrevem ciclos de teste conceitual, resposta individual, "
            "debate entre pares e nova resposta."
        ),
        "evidence_strength": "alta",
        "steps": ["resposta individual", "justificativa curta", "comparacao de raciocinios", "nova tentativa"],
        "resource": {
            "type": "peer_instruction",
            "title": "Ciclo de Peer Instruction adaptada",
            "description": "Pergunta conceitual objetiva para revisar uma compreensao ainda instavel.",
            "url": "",
            "content": (
                "Aplique uma pergunta curta, peca justificativa individual, compare duas respostas possiveis "
                "e reaplique uma questao semelhante apos a discussao."
            ),
        },
    },
    "collective_recurrence": {
        "situation": "Duvida conceitual recorrente na turma",
        "title": "intervencao coletiva orientada por dados",
        "evidence": (
            "Freeman et al. associam aprendizagem ativa a melhor desempenho que aulas expositivas; "
            "Ribeiro et al. usam testes conceituais para orientar a acao docente."
        ),
        "evidence_strength": "alta",
        "steps": [
            "mini revisao de 10 a 15 minutos",
            "questao conceitual diagnostica",
            "discussao em grupo se houver respostas divididas",
            "nova tentativa",
        ],
        "resource": {
            "type": "class_intervention",
            "title": "Mini revisao coletiva orientada por duvidas",
            "description": "Plano curto para transformar recorrencia de perguntas em acao de sala.",
            "url": "",
            "content": (
                "Leve exemplos reais das duvidas da turma, retome o conceito central, aplique uma questao "
                "diagnostica e promova discussao entre pares se houver divisao."
            ),
        },
    },
    "low_understanding": {
        "situation": "Baixa compreensao conceitual",
        "title": "revisitacao do conceito com nova abordagem",
        "evidence": (
            "No fluxo de Ribeiro et al., rendimento abaixo de 30% pede revisitar o conceito, "
            "esclarecer duvidas e aplicar nova questao."
        ),
        "evidence_strength": "alta",
        "steps": [
            "voltar ao pre-requisito imediato",
            "reexplicar com linguagem mais simples",
            "usar analogia",
            "aplicar nova pergunta basica",
        ],
        "resource": {
            "type": "reteaching_script",
            "title": "Roteiro de reexplicacao com nova abordagem",
            "description": "Intervencao para quando ainda faltam elementos minimos para argumentar.",
            "url": "",
            "content": (
                "Nao avance para aplicacoes complexas. Reexplique o conceito-base, mostre um exemplo minimo "
                "e verifique entendimento com uma pergunta direta."
            ),
        },
    },
    "intermediate_understanding": {
        "situation": "Compreensao intermediaria da turma",
        "title": "discussao em pequenos grupos",
        "evidence": (
            "Ribeiro et al. indicam discussao em grupos quando acertos ficam entre 30% e 70%, "
            "preferencialmente com estudantes que deram respostas diferentes."
        ),
        "evidence_strength": "alta",
        "steps": [
            "formar grupos de 2 a 5 estudantes",
            "misturar respostas diferentes",
            "pedir defesa do raciocinio",
            "reaplicar questao semelhante",
        ],
        "resource": {
            "type": "group_discussion",
            "title": "Discussao entre pares com nova tentativa",
            "description": "Atividade para consolidar conceito quando a turma esta dividida.",
            "url": "",
            "content": (
                "Organize duplas ou trios com respostas diferentes. Cada estudante defende sua resposta; "
                "depois o professor reaplica questao semelhante."
            ),
        },
    },
    "high_understanding": {
        "situation": "Alta compreensao da turma",
        "title": "fechamento conceitual breve e avanco",
        "evidence": (
            "Na Peer Instruction descrita por Ribeiro et al., rendimento igual ou superior a 70% "
            "indica fechamento dos pontos fundamentais e avanco."
        ),
        "evidence_strength": "alta",
        "steps": [
            "sintese curta do ponto-chave",
            "registro de erro comum",
            "material complementar para poucos alunos",
            "avanco ao proximo topico",
        ],
        "resource": {
            "type": "closure",
            "title": "Fechamento breve",
            "description": "Sintese para consolidar sem gastar tempo com intervencao longa.",
            "url": "",
            "content": (
                "Explique o ponto central em 2 minutos, mostre um erro comum e indique apoio individual "
                "ou material complementar aos poucos alunos com duvida."
            ),
        },
    },
    "procedural_guided_practice": {
        "situation": "Duvida procedimental ou de resolucao de exercicio",
        "title": "pratica guiada ativa",
        "evidence": (
            "Freeman et al. incluem resolucao de problemas em grupo, worksheets e tutoriais como active learning. "
            "Forca media no mapeamento atual por faltar artigo especifico sobre worked examples/guided practice."
        ),
        "evidence_strength": "media",
        "steps": [
            "decompor o exercicio em etapas",
            "pedir decisao sobre o proximo passo",
            "oferecer feedback imediato",
            "mostrar a resolucao completa apenas ao final",
        ],
        "resource": {
            "type": "guided_practice",
            "title": "Pratica guiada por etapas",
            "description": "Roteiro para evitar resolver tudo de uma vez e manter o estudante ativo.",
            "url": "",
            "content": (
                "Divida o problema em blocos. Antes de cada bloco, pergunte qual e o proximo passo e por que. "
                "Corrija o raciocinio, avance gradualmente e feche com uma resolucao completa."
            ),
        },
    },
    "prerequisite_gap": {
        "situation": "Duvida por possivel lacuna de pre-requisito",
        "title": "retomada diagnostica de pre-requisito",
        "evidence": (
            "O mapeamento atual sustenta a retomada pela adaptacao ao nivel de compreensao em Peer Instruction, "
            "mas marca forca media/baixa por ainda faltar referencia especifica sobre prior knowledge e scaffolding."
        ),
        "evidence_strength": "media/baixa",
        "steps": [
            "inferir o pre-requisito ausente",
            "revisar o conceito-base",
            "aplicar pergunta simples de verificacao",
            "retornar ao conteudo principal",
        ],
        "resource": {
            "type": "prerequisite_check",
            "title": "Checklist de pre-requisito",
            "description": "Diagnostico rapido antes de retomar o tema principal.",
            "url": "",
            "content": (
                "Pergunte qual conteudo anterior e necessario, revise esse ponto em poucos minutos "
                "e aplique uma pergunta basica antes de voltar ao topico atual."
            ),
        },
    },
}

INTERVENTION_LIBRARY = DOCUMENT_INTERVENTION_LIBRARY


def _choose_intervention_profile(
    *,
    question: str,
    topic: str,
    category: str,
    sample_answer: str,
    inferred_context: str,
    count: int,
    total_questions: int,
) -> Tuple[str, Dict[str, Any], List[str]]:
    text = _normalize_text(" ".join([question, topic, category, sample_answer]))
    matched: List[str] = []
    share = (count / total_questions) if total_questions > 0 else 0.0
    is_recurring = count >= 8 or share >= 0.2
    is_intermediate = count >= 5 or share >= 0.08

    prerequisite_terms = [
        "pre requisito",
        "prerequisito",
        "conteudo anterior",
        "nao lembro do anterior",
        "nao sei o basico",
        "depende de que",
        "base para comecar",
    ]
    if any(term in text for term in prerequisite_terms):
        matched.append("sinais de lacuna de pre-requisito ou conteudo anterior ausente")
        return "prerequisite_gap", INTERVENTION_LIBRARY["prerequisite_gap"], matched

    low_understanding_terms = [
        "nao sei nem por onde comecar",
        "nao entendi nada",
        "nao entendi esse conteudo",
        "nao sei o que significa",
        "estou perdido",
        "perdido",
    ]
    if any(term in text for term in low_understanding_terms):
        matched.append("manifestacao de baixa compreensao conceitual")
        return "low_understanding", INTERVENTION_LIBRARY["low_understanding"], matched

    partial_terms = [
        "mais ou menos",
        "acho que",
        "nao sei explicar",
        "sei aplicar as vezes",
        "as vezes",
        "quando muda o exemplo",
        "confund",
        "diferenca entre",
    ]
    if any(term in text for term in partial_terms):
        matched.append("sinais de compreensao parcial ou instavel")
        return "partial_understanding", INTERVENTION_LIBRARY["partial_understanding"], matched

    procedural_terms = [
        "passo a passo",
        "como resolvo",
        "como resolver",
        "resolver essa questao",
        "sei a formula",
        "nao sei aplicar",
        "travei",
        "calcular",
        "calculo",
    ]
    if inferred_context == "programacao":
        matched.append("contexto de programacao tratado como duvida procedimental")
        return "procedural_guided_practice", INTERVENTION_LIBRARY["procedural_guided_practice"], matched
    if category in {"calculo", "exercicio"} or any(term in text for term in procedural_terms):
        matched.append("dificuldade ligada a execucao de procedimento ou resolucao de exercicio")
        return "procedural_guided_practice", INTERVENTION_LIBRARY["procedural_guided_practice"], matched

    if is_recurring:
        matched.append("recorrencia coletiva detectada por volume relativo ou absoluto de perguntas")
        return "collective_recurrence", INTERVENTION_LIBRARY["collective_recurrence"], matched

    if is_intermediate:
        matched.append("recorrencia moderada sugere compreensao intermediaria da turma")
        return "intermediate_understanding", INTERVENTION_LIBRARY["intermediate_understanding"], matched

    if total_questions >= 20 and count <= 2:
        matched.append("duvida pontual em turma com baixo sinal de recorrencia")
        return "high_understanding", INTERVENTION_LIBRARY["high_understanding"], matched

    matched.append("pergunta conceitual simples ou pedido de definicao/explicacao")
    return "conceptual_simple", INTERVENTION_LIBRARY["conceptual_simple"], matched


def _build_intervention_prompt(topic: str, profile: Dict[str, Any]) -> str:
    steps = " + ".join(profile["steps"])
    return (
        f"Aplique uma intervencao de {profile['title']} em {topic}: {steps}. "
        "Use ate 20 minutos e finalize com uma evidencia observavel de entendimento."
    )


def _build_intervention_reason(
    *,
    count: int,
    share: str,
    matched: List[str],
    profile: Dict[str, Any],
    reason_suffix: str,
) -> str:
    trigger_text = "; ".join(matched)
    return (
        f"Tema recorrente com {count} ocorrencias ({share}) no periodo atual. "
        f"Criterio usado: {trigger_text}. "
        f"Situacao mapeada: {profile['situation']}. "
        f"Base pedagogica: {profile['evidence']} "
        f"Forca da evidencia: {profile['evidence_strength']}."
        f"{reason_suffix}"
    )


def _deterministic_template_index(topic: str, category: str) -> int:
    key = f"{_normalize_text(topic)}|{_normalize_text(category)}"
    score = sum(ord(ch) for ch in key)
    return score % 3


def _dedupe_top_questions(top_questions: List[Dict[str, Any]], limit: int = 6) -> List[Dict[str, Any]]:
    """Mantem apenas a melhor ocorrencia por topico para evitar IDs duplicados."""
    by_topic: Dict[str, Dict[str, Any]] = {}
    for item in top_questions:
        topic = (item.get("topic") or item.get("question") or "").strip()
        if not topic:
            continue
        key = _normalize_text(topic)
        count = int(item.get("count") or 0)
        prev = by_topic.get(key)
        if not prev or count > int(prev.get("count") or 0):
            by_topic[key] = item
    deduped = list(by_topic.values())
    deduped.sort(key=lambda q: int(q.get("count") or 0), reverse=True)
    return deduped[:limit]


FUNCTION_KEYWORDS = ["funcao", "funcoes", "function", "functions"]
PROGRAMMING_HINTS = [
    "python",
    "codigo",
    "programacao",
    "parametro",
    "parametros",
    "argumento",
    "argumentos",
    "retorno",
    "return",
    "def ",
    "variavel",
    "chamar",
    "chamada",
    "assinatura",
    "script",
]
MATH_HINTS = [
    "matematica",
    "dominio",
    "imagem",
    "grafico",
    "equacao",
    "f x",
    "derivada",
    "integral",
    "limite",
    "parabola",
    "raiz",
    "polinomio",
    "seno",
    "cosseno",
]


def _count_hints(text: str, hints: List[str]) -> int:
    return sum(1 for hint in hints if hint in text)


def _infer_functions_context(question: str, topic: str, sample_answer: str) -> str:
    """
    Classifica contexto de "funções" entre programação e matemática.
    Retorna: "programacao", "matematica" ou "" (indefinido).
    """
    question_n = _normalize_text(question)
    topic_n = _normalize_text(topic)
    answer_n = _normalize_text(sample_answer)
    combined_n = " ".join(part for part in [question_n, topic_n, answer_n] if part).strip()

    if not combined_n:
        return ""
    if not any(kw in combined_n for kw in FUNCTION_KEYWORDS):
        return ""

    prog_score = _count_hints(combined_n, PROGRAMMING_HINTS)
    math_score = _count_hints(combined_n, MATH_HINTS)

    # Sinais fortes em resposta com código: "def ..." e "return".
    answer_raw = (sample_answer or "").lower()
    if "def " in answer_raw:
        prog_score += 2
    if "return" in answer_raw:
        prog_score += 1
    if "f(x" in answer_raw or "f(x)" in answer_raw:
        math_score += 1

    if prog_score >= 2 and prog_score > math_score:
        return "programacao"
    if math_score >= 2 and math_score > prog_score:
        return "matematica"
    return ""


def _refine_topic_with_context(question: str, topic: str, sample_answer: str) -> tuple[str, str]:
    """Refina tópico com heurística determinística de contexto pergunta+resposta."""
    inferred = _infer_functions_context(question, topic, sample_answer)
    if not inferred:
        return topic, ""

    topic_n = _normalize_text(topic)
    question_n = _normalize_text(question)

    if inferred == "programacao":
        if "python" in topic_n:
            return topic, inferred
        if "func" in topic_n or "func" in question_n:
            return "Funcoes em Python", inferred
        return topic, inferred

    if inferred == "matematica":
        if "matemat" in topic_n:
            return topic, inferred
        if "func" in topic_n or "func" in question_n:
            return "Funcoes matematicas", inferred
    return topic, inferred


def _load_feedback() -> List[Dict[str, Any]]:
    if not INTERVENTION_FEEDBACK_FILE.exists():
        return []
    try:
        return json.loads(INTERVENTION_FEEDBACK_FILE.read_text(encoding="utf-8"))
    except Exception:
        return []


def _save_feedback(items: List[Dict[str, Any]]) -> None:
    INTERVENTION_FEEDBACK_FILE.parent.mkdir(parents=True, exist_ok=True)
    INTERVENTION_FEEDBACK_FILE.write_text(
        json.dumps(items, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )


def _latest_decision_map(user_id: str, subject: str) -> Dict[str, str]:
    feedback = _load_feedback()
    latest: Dict[str, Dict[str, Any]] = {}
    for item in feedback:
        if item.get("user_id") != user_id:
            continue
        if item.get("subject") != subject:
            continue
        suggestion_id = item.get("suggestion_id")
        if not suggestion_id:
            continue
        prev = latest.get(suggestion_id)
        if not prev or item.get("created_at", "") > prev.get("created_at", ""):
            latest[suggestion_id] = item
    return {k: v.get("decision", "") for k, v in latest.items()}


def build_subject_innovation_suggestions(
    *,
    user_id: str,
    subject: str,
    analytics: Dict[str, Any],
    files: List[Dict[str, Any]],
) -> Dict[str, Any]:
    total_questions = int(analytics.get("total_questions", 0) or 0)
    top_questions = analytics.get("top_questions", []) or []

    if not top_questions:
        return {
            "subject": subject,
            "period_days": int(analytics.get("period_days", 30) or 30),
            "suggestions": [],
        }

    decision_map = _latest_decision_map(user_id, subject)

    local_material_names = [
        (f.get("nome") or f.get("name") or "").strip() for f in files if (f.get("nome") or f.get("name"))
    ]

    suggestions: List[Dict[str, Any]] = []
    for q in _dedupe_top_questions(top_questions, limit=6):
        question = (q.get("question") or "").strip()
        sample_answer = (q.get("sample_answer") or "").strip()
        raw_topic = (q.get("topic") or "").strip() or (question or "Tema relevante")
        topic, inferred_context = _refine_topic_with_context(question, raw_topic, sample_answer)
        count = int(q.get("count") or 0)
        category = (q.get("category") or "outros").strip() or "outros"
        profile_key, profile, matched_signals = _choose_intervention_profile(
            question=question,
            topic=topic,
            category=category,
            sample_answer=sample_answer,
            inferred_context=inferred_context,
            count=count,
            total_questions=total_questions,
        )
        suggestion_id = f"{subject.lower()}:{_slugify(topic)}:{profile_key}"

        resources: List[Dict[str, str]]
        profile_resource = dict(profile["resource"])

        matches = [name for name in local_material_names if _normalize_text(topic) in _normalize_text(name)]
        if matches:
            resources = [
                {
                    "type": "existing_material",
                    "title": f"Material ja disponivel: {matches[0]}",
                    "description": "Recomendado para reforco imediato em aula ou monitoria.",
                    "url": "",
                    "content": "",
                },
                profile_resource,
            ]
        else:
            resources = [profile_resource]

        share = f"{(count / total_questions * 100):.1f}%" if total_questions > 0 else "0%"
        reason_suffix = ""
        if inferred_context == "programacao":
            reason_suffix = " Contexto pergunta+resposta indica funcoes em programacao (Python)."
        elif inferred_context == "matematica":
            reason_suffix = " Contexto pergunta+resposta indica funcoes matematicas."
        suggestions.append(
            {
                "id": suggestion_id,
                "kind": "duvida",
                "title": f"{profile['situation']}: {topic}",
                "prompt": _build_intervention_prompt(topic, profile),
                "reason": _build_intervention_reason(
                    count=count,
                    share=share,
                    matched=matched_signals,
                    profile=profile,
                    reason_suffix=reason_suffix,
                ),
                "priority": _priority_from_count(count, total_questions),
                "related_topic": topic,
                "category": category,
                "resources": resources,
                "teacher_decision": decision_map.get(suggestion_id) or "pendente",
            }
        )

    return {
        "subject": subject,
        "period_days": int(analytics.get("period_days", 30) or 30),
        "suggestions": suggestions,
    }


def save_intervention_feedback(
    *,
    user_id: str,
    subject: str,
    suggestion_id: str,
    decision: str,
) -> Dict[str, Any]:
    if decision not in {"aceitar", "recusar"}:
        raise ValueError("Decisao invalida. Use 'aceitar' ou 'recusar'.")

    created_at = datetime.utcnow().isoformat() + "Z"
    payload = {
        "user_id": user_id,
        "subject": subject,
        "suggestion_id": suggestion_id,
        "decision": decision,
        "created_at": created_at,
    }

    items = _load_feedback()
    items.append(payload)
    _save_feedback(items)
    return payload

