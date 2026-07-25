"""Serviço de analytics: categorização de dúvidas e métricas agregadas.

Clusterização: usa embeddings (Sentence Transformers) + HDBSCAN para agrupar
perguntas semanticamente similares (ex: "o que são limites" e "o que é limite").
Modelo: EMBEDDING_MODEL (all-MiniLM-L6-v2 ou paraphrase-multilingual).
"""
from collections import defaultdict
import re
import unicodedata
from typing import Any, Dict, List, Tuple

from app.services.llm_service import extract_topics_from_questions
from app.services.questions_service import (
    get_questions_by_subject,
    get_questions_by_day,
    get_questions_by_week,
    get_subjects_with_questions,
    get_top_questions_by_subject,
)

# Categorias por regras ponderadas para reduzir ambiguidades e falso-positivos.
# Cada regex adiciona pontos para a categoria; o maior score vence.
CATEGORY_PATTERNS: Dict[str, List[Tuple[str, int]]] = {
    "definicao": [
        (r"\bo que (?:e|sao)\b", 6),
        (r"\b(?:qual|quais) (?:e|sao)\b", 4),
        (r"\bdefin(?:icao|ir|a|e)\w*\b", 5),
        (r"\bsignificad\w*\b", 4),
        (r"\bconceito de\b", 3),
    ],
    "exercicio": [
        (r"\bexercic\w*\b", 5),
        (r"\bresolv\w*\b", 5),
        (r"\bquest(?:ao|oes)?\b", 4),
        (r"\bproblema\w*\b", 4),
        (r"\batividade\w*\b", 3),
        (r"\blista\b", 3),
        (r"\bpasso a passo\b", 4),
    ],
    "calculo": [
        (r"\bcalcul\w*\b", 5),
        (r"\bformula\w*\b", 4),
        (r"\bresultado\w*\b", 3),
        (r"\bquanto\b", 3),
        (r"\bderivad\w*\b", 5),
        (r"\bintegr\w*\b", 5),
        (r"\blimit\w*\b", 4),
        (r"\bequac\w*\b", 3),
        (r"\bconta\w*\b", 2),
    ],
    "conceito": [
        (r"\bconceito\w*\b", 4),
        (r"\bexplic\w*\b", 5),
        (r"\bentend\w*\b", 4),
        (r"\bcomo funciona\b", 5),
        (r"\bdiferenca entre\b", 5),
        (r"\binterpret\w*\b", 4),
        (r"\bpor que\b", 4),
    ],
    "exemplos": [
        (r"\bexemplo\w*\b", 6),
        (r"\bexemplifi\w*\b", 5),
        (r"\bcaso pratico\b", 4),
        (r"\baplicac\w*\b", 3),
    ],
    "teoria": [
        (r"\bteorema\w*\b", 5),
        (r"\bdemonstrac\w*\b", 5),
        (r"\bprova\w*\b", 4),
        (r"\bdemonstre\b", 4),
        (r"\bpropriedad\w*\b", 4),
        (r"\bregra\w*\b", 3),
        (r"\blei(?:es)?\b", 3),
    ],
}

CATEGORY_TIE_BREAKER: List[str] = [
    "exercicio",
    "exemplos",
    "calculo",
    "definicao",
    "conceito",
    "teoria",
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


def _normalize_for_category(text: str) -> str:
    normalized = unicodedata.normalize("NFD", text.lower())
    normalized = "".join(ch for ch in normalized if unicodedata.category(ch) != "Mn")
    normalized = re.sub(r"[^a-z0-9\s]", " ", normalized)
    return re.sub(r"\s+", " ", normalized).strip()


def _clean_question_text(question: str) -> str:
    """Remove prefixos conversacionais que geram ruído de classificação."""
    text = _normalize_for_category(question)
    return re.sub(r"^(?:(?:oi+|ola+|hey+|e|entao|tipo)\s+)+", "", text).strip()


def _score_categories(text: str) -> Dict[str, int]:
    scores: Dict[str, int] = defaultdict(int)
    for category, patterns in CATEGORY_PATTERNS.items():
        for pattern, weight in patterns:
            if re.search(pattern, text):
                scores[category] += weight

    # Sinais de intenção refinam empates frequentes.
    if re.search(r"\b(?:me )?da exemplos?\b", text):
        scores["exemplos"] += 2
    if re.search(r"\b(?:como|pode) (?:resolver|fazer|calcular)\b", text):
        scores["exercicio"] += 2
        scores["calculo"] += 1
    if re.search(r"\b(?:explic\w*|entend\w*)\b", text) and not re.search(r"\b(?:calcular|resolver|calcule|resolva)\b", text):
        scores["conceito"] += 2
    if re.search(r"\bo que (?:e|sao)\b", text):
        scores["definicao"] += 5

    return scores


def _merge_weighted_scores(base: Dict[str, float], incoming: Dict[str, int], weight: float) -> None:
    for category, score in incoming.items():
        base[category] = base.get(category, 0.0) + (score * weight)


def _intent_category_from_question(question_text: str) -> str:
    """Detecta intenção explícita da pergunta para evitar viés do tópico."""
    if not question_text:
        return ""

    if re.search(r"\b(?:o que|qual|quais) (?:e|sao)\b", question_text) or re.search(
        r"\b(?:defin(?:ir|a|icao)|significad\w*)\b", question_text
    ):
        return "definicao"

    if re.search(r"\b(?:explic\w*|entend\w*|como funciona|diferenca entre|por que)\b", question_text):
        return "conceito"

    if re.search(r"\b(?:exemplo\w*|exemplifi\w*)\b", question_text):
        return "exemplos"

    if re.search(r"\b(?:exercic\w*|resolv\w*|quest(?:ao|oes)?|passo a passo)\b", question_text):
        return "exercicio"

    if re.search(r"\b(?:teorema\w*|demonstrac\w*|prova\w*|demonstre|propriedad\w*)\b", question_text):
        return "teoria"

    if re.search(r"\b(?:calcul\w*|formula\w*|resultado\w*|derivad\w*|integr\w*|limit\w*|equac\w*)\b", question_text):
        return "calculo"

    return ""


def categorize_question(question: str, topic: str = "", sample_answer: str = "") -> str:
    """Categoriza pergunta por heurística ponderada (regex + contexto)."""
    if not any(part and part.strip() for part in [question, topic, sample_answer]):
        return "outros"

    question_text = _clean_question_text(question)
    explicit_intent = _intent_category_from_question(question_text)
    if explicit_intent:
        return explicit_intent

    topic_text = _normalize_for_category(topic)
    answer_text = _normalize_for_category(sample_answer)

    weighted_scores: Dict[str, float] = {}
    if question_text:
        _merge_weighted_scores(weighted_scores, _score_categories(question_text), 1.0)
    if topic_text:
        _merge_weighted_scores(weighted_scores, _score_categories(topic_text), 0.65)
    if answer_text:
        _merge_weighted_scores(weighted_scores, _score_categories(answer_text), 0.45)

    if not weighted_scores:
        return "outros"

    best_score = max(weighted_scores.values())
    epsilon = 1e-9
    best_categories = [cat for cat, score in weighted_scores.items() if abs(score - best_score) <= epsilon]
    if len(best_categories) == 1:
        return best_categories[0]

    for category in CATEGORY_TIE_BREAKER:
        if category in best_categories:
            return category

    return "outros"


def _build_question_answer_map(questions: List[Dict[str, Any]]) -> Dict[str, str]:
    """Mapeia pergunta normalizada para uma resposta representativa (mais longa)."""
    key_to_answer: Dict[str, str] = {}
    for q in questions:
        question = (q.get("question") or "").strip()
        if not question:
            continue
        answer = (q.get("answer") or "").strip()
        if not answer:
            continue
        key = question.lower().strip()
        prev = key_to_answer.get(key, "")
        if len(answer) > len(prev):
            key_to_answer[key] = answer
    return key_to_answer


def _cluster_questions_by_embedding(
    questions_with_counts: List[Tuple[str, int]],
    n_clusters_target: int = 10,
) -> List[Dict[str, Any]]:
    """
    Agrupa perguntas semanticamente similares via embeddings + clustering.
    Retorna lista de clusters com topic, question (representante), count, category.
    Usa HDBSCAN quando possível (detecta n° de clusters automaticamente) ou
    AgglomerativeClustering como fallback.
    """
    if not questions_with_counts:
        return []

    texts = [q[0] for q in questions_with_counts]
    counts = [q[1] for q in questions_with_counts]

    try:
        from app.core.vectorstore import _load_embedding_model
        from app.config import EMBEDDING_MODEL
        import numpy as np

        model = _load_embedding_model(EMBEDDING_MODEL)
        embeddings = model.encode(
            texts,
            convert_to_numpy=True,
            normalize_embeddings=True,
            show_progress_bar=False,
        )

        n_unique = len(texts)
        n_clusters = min(n_clusters_target, max(1, n_unique // 2))

        try:
            from sklearn.cluster import HDBSCAN
            clusterer = HDBSCAN(min_cluster_size=max(2, n_unique // 15), min_samples=1)
            labels = clusterer.fit_predict(embeddings)
            # HDBSCAN usa -1 para ruído; atribui a cluster 0
            labels = [l if l >= 0 else 0 for l in labels]
        except Exception:
            from sklearn.cluster import AgglomerativeClustering
            clusterer = AgglomerativeClustering(n_clusters=n_clusters, linkage="average")
            labels = clusterer.fit_predict(embeddings)

        # Agrupar por cluster
        cluster_data: Dict[int, Dict[str, Any]] = {}
        for i, (text, count) in enumerate(zip(texts, counts)):
            lbl = int(labels[i])
            if lbl not in cluster_data:
                cluster_data[lbl] = {
                    "questions": [],
                    "counts": [],
                    "total_count": 0,
                }
            cluster_data[lbl]["questions"].append(text)
            cluster_data[lbl]["counts"].append(count)
            cluster_data[lbl]["total_count"] += count

        # Para cada cluster: pegar pergunta mais frequente como representante
        result = []
        for lbl, data in cluster_data.items():
            idx_max = data["counts"].index(max(data["counts"]))
            rep = data["questions"][idx_max]
            result.append({
                "question": rep,
                "count": data["total_count"],
                "cluster_id": lbl,
            })
        result.sort(key=lambda x: x["count"], reverse=True)
        return result[:n_clusters_target]
    except Exception as e:
        import logging
        logging.getLogger(__name__).warning("Clusterização por embedding falhou: %s", e)
        return [{"question": q[0], "count": q[1], "cluster_id": i} for i, q in enumerate(questions_with_counts[:n_clusters_target])]


def get_analytics_by_subject(subject: str, days: int = 30) -> Dict[str, Any]:
    """
    Retorna analytics completo para uma matéria:
    - total_questions, unique_users, top_questions (clusterizados por embedding)
    - by_category: {categoria: count}
    - by_period: [{date, count, most_frequent_question, most_frequent_count}] por dia
    - by_week: [{week_start, week_end, label, count, most_frequent_question, most_frequent_count}]
    - questions_sample: [{question, count, category, topic}] top 10
    - period_days: período usado (7, 30 ou 90)
    """
    questions = get_questions_by_subject(subject, limit=2000, days=days)
    top_questions = get_top_questions_by_subject(subject, top_n=30, days=days)
    questions_by_day_list = get_questions_by_day(subject, days=days)
    questions_by_week_list = get_questions_by_week(subject, days=days)

    unique_users = len(set(q.get("user_id", "") for q in questions if q.get("user_id")))

    by_category: Dict[str, int] = defaultdict(int)
    for q in questions:
        by_category[
            categorize_question(
                q.get("question", ""),
                sample_answer=q.get("answer", ""),
            )
        ] += 1

    # by_period: inclui dúvida mais frequente por dia
    by_period = [
        {
            "date": d["date"],
            "count": d["count"],
            "most_frequent_question": d.get("most_frequent_question", ""),
            "most_frequent_count": d.get("most_frequent_count", 0),
        }
        for d in questions_by_day_list
    ]

    by_week = [
        {
            "week_start": w["week_start"],
            "week_end": w["week_end"],
            "label": w["label"],
            "count": w["count"],
            "most_frequent_question": w.get("most_frequent_question", ""),
            "most_frequent_count": w.get("most_frequent_count", 0),
        }
        for w in questions_by_week_list
    ]

    # Clusterização por embedding para top dúvidas (ex: "o que são limites" -> "Cálculo de Limites")
    q_with_counts = [(tq["question"], tq["count"]) for tq in top_questions]
    clustered = _cluster_questions_by_embedding(q_with_counts, n_clusters_target=10)

    # Enriquecer clusters com topic (LLM) e category
    key_to_cat: Dict[str, str] = {}
    for q in questions:
        text = (q.get("question") or "").strip()
        if text:
            key_to_cat[text.lower().strip()] = categorize_question(
                text,
                sample_answer=q.get("answer", ""),
            )
    key_to_answer = _build_question_answer_map(questions)

    qtexts = [c["question"] for c in clustered]
    topics = extract_topics_from_questions(qtexts) if qtexts else []

    top_questions_with_topic = []
    questions_sample = []
    for i, c in enumerate(clustered):
        qtext = c["question"]
        count = c["count"]
        topic = topics[i] if i < len(topics) else (qtext[:40] + "…" if len(qtext) > 40 else qtext)
        sample_answer = key_to_answer.get(qtext.lower().strip(), "")
        cat = categorize_question(
            qtext,
            topic=topic,
            sample_answer=sample_answer,
        )
        if cat == "outros":
            cat = key_to_cat.get(qtext.lower().strip(), "outros")
        top_questions_with_topic.append({
            "question": qtext,
            "topic": topic,
            "count": count,
            "category": cat,
            "sample_answer": sample_answer,
        })
        questions_sample.append({
            "question": qtext,
            "count": count,
            "category": cat,
            "topic": topic,
            "sample_answer": sample_answer,
        })

    return {
        "subject": subject,
        "total_questions": len(questions),
        "unique_users": unique_users,
        "top_questions": top_questions_with_topic,
        "by_category": dict(by_category),
        "by_period": by_period,
        "by_week": by_week,
        "questions_sample": questions_sample,
        "period_days": days,
    }


def get_all_subjects_analytics(subjects: List[str], days: int = 30) -> List[Dict[str, Any]]:
    """Retorna analytics resumido para lista de matérias."""
    result = []
    for subj in subjects:
        data = get_analytics_by_subject(subj, days=days)
        result.append({
            "subject": data["subject"],
            "total_questions": data["total_questions"],
            "unique_users": data["unique_users"],
            "top_questions": data["top_questions"],
            "by_category": data["by_category"],
            "by_period": data["by_period"],
            "by_week": data["by_week"],
            "questions_sample": data["questions_sample"],
            "period_days": data.get("period_days", days),
        })
    return result
