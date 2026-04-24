"""Sugestoes de intervencao pedagogica e feedback do professor."""
from __future__ import annotations

import json
import re
import unicodedata
from datetime import datetime
from typing import Any, Dict, List

from app.config import DATA_DIR
from sentence_transformers import SentenceTransformer
import faiss

# Initialize FAISS index and Sentence Transformer
MODEL_NAME = "all-MiniLM-L6-v2"
model = SentenceTransformer(MODEL_NAME)
index = faiss.IndexFlatL2(384)  # 384 is the embedding size for the model

# Function to add data to FAISS index
def add_to_index(data: List[str]):
    embeddings = model.encode(data)
    index.add(embeddings)

# Function to retrieve relevant data
def retrieve_context(query: str, top_k: int = 5) -> List[str]:
    query_embedding = model.encode([query])
    distances, indices = index.search(query_embedding, top_k)
    return [data[i] for i in indices[0] if i < len(data)]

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
        category_label = category.capitalize()
        suggestion_id = f"{subject.lower()}:{_slugify(topic)}"

        templates = _resource_templates(subject, topic, category_label)
        resources: List[Dict[str, str]]

        matches = [name for name in local_material_names if _normalize_text(topic) in _normalize_text(name)]
        if matches:
            resources = [
                {
                    "type": "existing_material",
                    "title": f"Material ja disponivel: {matches[0]}",
                    "description": "Recomendado para reforco imediato em aula ou monitoria.",
                    "url": "",
                    "content": "",
                }
            ]
        else:
            resources = [templates[_deterministic_template_index(topic, category)]]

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
                "title": f"Intervencao para reduzir duvidas em {topic}",
                "prompt": (
                    f"Aplique uma intervencao curta em {topic}: revisao conceitual + exercicios graduais + "
                    "material de apoio em ate 20 minutos."
                ),
                "reason": (
                    f"Tema recorrente com {count} ocorrencias ({share}) no periodo atual; "
                    "vale reforco imediato para reduzir repeticao de duvidas."
                    f"{reason_suffix}"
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
