"""Serviço de analytics: categorização de dúvidas e métricas agregadas."""
from collections import defaultdict
from datetime import datetime, timedelta
from typing import Any, Dict, List, Tuple

from app.services.llm_service import extract_topics_from_questions
from app.services.questions_service import (
    get_questions_by_subject,
    get_subjects_with_questions,
    get_top_questions_by_subject,
)

# Categorias e palavras-chave (ordem importa: primeira match vence)
CATEGORY_KEYWORDS: List[Tuple[str, List[str]]] = [
    ("definicao", ["o que é", "definição", "significado", "conceito de", "o que significa", "defina"]),
    ("exercicio", ["exercício", "resolver", "questão", "problema", "calcule", "resolva", "questao"]),
    ("calculo", ["calcular", "como calcular", "fórmula", "resultado", "quanto é", "quanto e"]),
    ("conceito", ["conceito", "explicar", "entender", "como funciona", "diferença entre", "diferenca"]),
    ("exemplos", ["exemplo", "exemplifique", "exemplo de", "mostre um exemplo"]),
    ("teoria", ["teorema", "demonstração", "prova", "demonstre", "demonstracao"]),
]

CATEGORY_LABELS: Dict[str, str] = {
    "definicao": "Definição",
    "exercicio": "Exercício",
    "calculo": "Cálculo",
    "conceito": "Conceito",
    "exemplos": "Exemplos",
    "teoria": "Teoria",
    "outros": "Outros",
}


def categorize_question(question: str) -> str:
    """Categoriza pergunta por heurística (keywords em português)."""
    if not question or not question.strip():
        return "outros"
    text = question.lower().strip()
    for cat, keywords in CATEGORY_KEYWORDS:
        for kw in keywords:
            if kw in text:
                return cat
    return "outros"


def get_analytics_by_subject(subject: str) -> Dict[str, Any]:
    """
    Retorna analytics completo para uma matéria:
    - total_questions, unique_users, top_questions
    - by_category: {categoria: count}
    - by_period: [{date: "YYYY-MM-DD", count: N}] últimos 30 dias
    - questions_sample: [{question, count, category}] top 15
    """
    questions = get_questions_by_subject(subject, limit=2000)
    top_questions = get_top_questions_by_subject(subject, top_n=15)

    unique_users = len(set(q.get("user_id", "") for q in questions if q.get("user_id")))

    by_category: Dict[str, int] = defaultdict(int)
    by_date: Dict[str, int] = defaultdict(int)

    for q in questions:
        cat = categorize_question(q.get("question", ""))
        by_category[cat] += 1

        ts = q.get("timestamp", "")
        if ts:
            try:
                dt = datetime.fromtimestamp(int(ts))
                by_date[dt.strftime("%Y-%m-%d")] += 1
            except (ValueError, TypeError):
                pass

    # Últimos 30 dias
    today = datetime.now().date()
    by_period = []
    for i in range(30):
        d = (today - timedelta(days=i)).strftime("%Y-%m-%d")
        by_period.append({"date": d, "count": by_date.get(d, 0)})
    by_period.reverse()

    # questions_sample com categoria
    key_to_cat: Dict[str, str] = {}
    for q in questions:
        text = (q.get("question") or "").strip()
        if not text:
            continue
        key = text.lower().strip()
        key_to_cat[key] = categorize_question(text)

    top_15 = top_questions[:15]
    qtexts = [tq.get("question", "") for tq in top_15]
    topics = extract_topics_from_questions(qtexts) if qtexts else []

    # Agrupar por tópico (dúvida ampla): soma counts e mantém pergunta exemplo
    topic_to_data: Dict[str, Dict[str, Any]] = {}
    for i, tq in enumerate(top_15):
        qtext = tq.get("question", "")
        count = tq.get("count", 0)
        key = qtext.lower().strip()
        cat = key_to_cat.get(key, "outros")
        topic = topics[i] if i < len(topics) else (qtext[:40] + "…" if len(qtext) > 40 else qtext)
        topic_key = topic.strip().lower()
        if topic_key not in topic_to_data:
            topic_to_data[topic_key] = {
                "topic": topic,
                "question": qtext,
                "count": 0,
                "category": cat,
            }
        topic_to_data[topic_key]["count"] += count
        if len(qtext) > len(topic_to_data[topic_key]["question"]):
            topic_to_data[topic_key]["question"] = qtext

    # Ordenar por count e pegar top 10 tópicos
    sorted_topics = sorted(
        topic_to_data.values(),
        key=lambda x: x["count"],
        reverse=True,
    )[:10]

    top_questions_with_topic = [
        {"question": t["question"], "topic": t["topic"], "count": t["count"]}
        for t in sorted_topics
    ]

    questions_sample = [
        {
            "question": t["question"],
            "count": t["count"],
            "category": t["category"],
            "topic": t["topic"],
        }
        for t in sorted_topics
    ]

    return {
        "subject": subject,
        "total_questions": len(questions),
        "unique_users": unique_users,
        "top_questions": top_questions_with_topic,
        "by_category": dict(by_category),
        "by_period": by_period,
        "questions_sample": questions_sample,
    }


def get_all_subjects_analytics(subjects: List[str]) -> List[Dict[str, Any]]:
    """Retorna analytics resumido para lista de matérias."""
    result = []
    for subj in subjects:
        data = get_analytics_by_subject(subj)
        result.append({
            "subject": data["subject"],
            "total_questions": data["total_questions"],
            "unique_users": data["unique_users"],
            "top_questions": data["top_questions"],
            "by_category": data["by_category"],
            "by_period": data["by_period"],
            "questions_sample": data["questions_sample"],
        })
    return result
