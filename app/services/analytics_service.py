"""Serviço de analytics: categorização de dúvidas e métricas agregadas.

Clusterização: usa embeddings (Sentence Transformers) + HDBSCAN para agrupar
perguntas semanticamente similares (ex: "o que são limites" e "o que é limite").
Modelo: EMBEDDING_MODEL (all-MiniLM-L6-v2 ou paraphrase-multilingual).
"""
from collections import defaultdict
from datetime import datetime, timedelta
from typing import Any, Dict, List, Tuple

from app.services.llm_service import extract_topics_from_questions
from app.services.questions_service import (
    get_questions_by_subject,
    get_questions_by_day,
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
    - questions_sample: [{question, count, category, topic}] top 10
    - period_days: período usado (7, 30 ou 90)
    """
    questions = get_questions_by_subject(subject, limit=2000, days=days)
    top_questions = get_top_questions_by_subject(subject, top_n=30, days=days)
    questions_by_day_list = get_questions_by_day(subject, days=days)

    unique_users = len(set(q.get("user_id", "") for q in questions if q.get("user_id")))

    by_category: Dict[str, int] = defaultdict(int)
    for q in questions:
        by_category[categorize_question(q.get("question", ""))] += 1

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

    # Clusterização por embedding para top dúvidas (ex: "o que são limites" -> "Cálculo de Limites")
    q_with_counts = [(tq["question"], tq["count"]) for tq in top_questions]
    clustered = _cluster_questions_by_embedding(q_with_counts, n_clusters_target=10)

    # Enriquecer clusters com topic (LLM) e category
    key_to_cat: Dict[str, str] = {}
    for q in questions:
        text = (q.get("question") or "").strip()
        if text:
            key_to_cat[text.lower().strip()] = categorize_question(text)

    qtexts = [c["question"] for c in clustered]
    topics = extract_topics_from_questions(qtexts) if qtexts else []

    top_questions_with_topic = []
    questions_sample = []
    for i, c in enumerate(clustered):
        qtext = c["question"]
        count = c["count"]
        topic = topics[i] if i < len(topics) else (qtext[:40] + "…" if len(qtext) > 40 else qtext)
        cat = key_to_cat.get(qtext.lower().strip(), "outros")
        top_questions_with_topic.append({"question": qtext, "topic": topic, "count": count})
        questions_sample.append({
            "question": qtext,
            "count": count,
            "category": cat,
            "topic": topic,
        })

    return {
        "subject": subject,
        "total_questions": len(questions),
        "unique_users": unique_users,
        "top_questions": top_questions_with_topic,
        "by_category": dict(by_category),
        "by_period": by_period,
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
            "questions_sample": data["questions_sample"],
            "period_days": data.get("period_days", days),
        })
    return result
