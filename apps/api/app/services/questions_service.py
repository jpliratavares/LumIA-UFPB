"""Serviço de persistência de perguntas no ChromaDB para analytics."""
import logging
import time
import uuid
from collections import defaultdict
from datetime import datetime, timedelta
from typing import List, Dict, Any

from app.config import CHROMA_HOST, CHROMA_PORT, CHROMA_PERSIST_PATH, EMBEDDING_MODEL

logger = logging.getLogger(__name__)

_questions_client = None
_questions_collection = None


class _QuestionsEmbeddingFunction:
    """Embedding leve para perguntas (usa SentenceTransformer)."""

    def __init__(self):
        from app.core.vectorstore import _load_embedding_model
        self.model = _load_embedding_model(EMBEDDING_MODEL)

    def name(self) -> str:
        """Requerido pelo ChromaDB para validação de embedding function."""
        return "sentence-transformer-questions"

    def __call__(self, input: List[str]) -> List[List[float]]:
        if not input:
            return []
        emb = self.model.encode(
            input,
            convert_to_numpy=True,
            normalize_embeddings=True,
            show_progress_bar=False,
        )
        return emb.tolist()

    def embed_query(self, input: str | List[str]):
        """Requerido pelo ChromaDB para queries. Retorna lista de arrays numpy."""
        if not input:
            return []
        texts = [input] if isinstance(input, str) else input
        emb = self.model.encode(
            texts,
            convert_to_numpy=True,
            normalize_embeddings=True,
            show_progress_bar=False,
        )
        return [emb[i] for i in range(len(emb))]


def _get_questions_client():
    global _questions_client
    if _questions_client is not None:
        return _questions_client
    import chromadb
    if CHROMA_HOST:
        _questions_client = chromadb.HttpClient(host=CHROMA_HOST, port=CHROMA_PORT)
    else:
        from pathlib import Path
        Path(CHROMA_PERSIST_PATH).mkdir(parents=True, exist_ok=True)
        _questions_client = chromadb.PersistentClient(path=CHROMA_PERSIST_PATH)
    return _questions_client


def _get_questions_collection():
    global _questions_collection
    if _questions_collection is not None:
        return _questions_collection
    client = _get_questions_client()
    _questions_collection = client.get_or_create_collection(
        name="lumia_questions",
        embedding_function=_QuestionsEmbeddingFunction(),
        metadata={"hnsw:space": "cosine"},
    )
    return _questions_collection


def save_question(user_id: str, subject: str, question: str, chat_id: str, answer: str = "") -> None:
    """Salva pergunta, disciplina, data e resposta no ChromaDB para analytics."""
    if not question or not question.strip():
        return
    try:
        coll = _get_questions_collection()
        coll.add(
            ids=[f"q_{uuid.uuid4().hex}"],
            documents=[question.strip()],
            metadatas=[{
                "user_id": user_id,
                "subject": subject,
                "timestamp": str(int(time.time())),
                "chat_id": chat_id,
                "answer": (answer or "")[:8000],
            }],
        )
        logger.debug("Pergunta salva: %s/%s", user_id, subject)
    except Exception as e:
        logger.warning("Falha ao salvar pergunta no ChromaDB: %s", e)


def get_questions_by_subject(
    subject: str,
    limit: int = 1000,
    days: int | None = None,
) -> List[Dict[str, Any]]:
    """
    Retorna todas as perguntas de uma matéria para analytics.
    days: se informado, filtra apenas perguntas dos últimos N dias.
    """
    try:
        coll = _get_questions_collection()
        if coll.count() == 0:
            return []
        res = coll.get(
            where={"subject": {"$eq": subject}},
            include=["documents", "metadatas"],
            limit=limit * 2 if days else limit,  # Busca extra para filtrar por data
        )
        out = []
        min_ts = int(time.time()) - (days * 24 * 60 * 60) if days and days > 0 else 0
        for i, doc in enumerate(res.get("documents") or []):
            meta = (res.get("metadatas") or [{}])[i] or {}
            ts_str = meta.get("timestamp", "")
            if days and days > 0 and ts_str:
                try:
                    if int(ts_str) < min_ts:
                        continue
                except (ValueError, TypeError):
                    pass
            out.append({
                "question": doc,
                "user_id": meta.get("user_id", ""),
                "subject": meta.get("subject", subject),
                "timestamp": meta.get("timestamp", ""),
                "chat_id": meta.get("chat_id", ""),
                "answer": meta.get("answer", ""),
            })
            if len(out) >= limit:
                break
        return out
    except Exception as e:
        logger.warning("Falha ao buscar perguntas: %s", e)
        return []


def get_subjects_with_questions() -> List[str]:
    """Retorna lista de matérias que possuem perguntas registradas."""
    try:
        coll = _get_questions_collection()
        if coll.count() == 0:
            return []
        res = coll.get(include=["metadatas"], limit=10000)
        subjects = set()
        for meta in (res.get("metadatas") or []):
            if meta and meta.get("subject"):
                subjects.add(meta["subject"])
        return sorted(subjects)
    except Exception as e:
        logger.warning("Falha ao listar matérias: %s", e)
        return []


def get_top_questions_by_subject(
    subject: str,
    top_n: int = 10,
    days: int | None = None,
) -> List[Dict[str, Any]]:
    """
    Retorna as dúvidas mais frequentes por matéria.
    Agrupa por texto normalizado (lowercase, strip) e conta ocorrências.
    days: se informado, considera apenas perguntas dos últimos N dias.
    """
    questions = get_questions_by_subject(subject, limit=2000, days=days)
    counts: Dict[str, int] = {}
    representatives: Dict[str, str] = {}
    for q in questions:
        text = (q.get("question") or "").strip()
        if not text:
            continue
        key = text.lower().strip()
        counts[key] = counts.get(key, 0) + 1
        if key not in representatives or len(text) > len(representatives.get(key, "")):
            representatives[key] = text
    sorted_items = sorted(counts.items(), key=lambda x: x[1], reverse=True)[:top_n]
    return [
        {"question": representatives[k], "count": v}
        for k, v in sorted_items
    ]


def get_questions_by_day(
    subject: str,
    days: int = 30,
) -> List[Dict[str, Any]]:
    """
    Retorna, para cada dia, a quantidade de perguntas e a dúvida mais frequente.
    Formato: [{date: "YYYY-MM-DD", count: N, most_frequent_question: str, most_frequent_count: int}]
    """
    questions = get_questions_by_subject(subject, limit=5000, days=days)

    # Por data: {date: {question_key: count}}
    by_date: Dict[str, Dict[str, int]] = defaultdict(lambda: {})
    representatives: Dict[str, str] = {}

    for q in questions:
        text = (q.get("question") or "").strip()
        if not text:
            continue
        ts = q.get("timestamp", "")
        if not ts:
            continue
        try:
            dt = datetime.fromtimestamp(int(ts))
            date_str = dt.strftime("%Y-%m-%d")
        except (ValueError, TypeError):
            continue
        key = text.lower().strip()
        by_date[date_str][key] = by_date[date_str].get(key, 0) + 1
        if key not in representatives or len(text) > len(representatives.get(key, "")):
            representatives[key] = text

    today = datetime.now().date()
    result = []
    for i in range(days):
        d = (today - timedelta(days=i)).strftime("%Y-%m-%d")
        day_counts = by_date.get(d, {})
        total = sum(day_counts.values())
        if day_counts:
            most_key = max(day_counts, key=day_counts.get)
            most_count = day_counts[most_key]
            most_q = representatives.get(most_key, most_key)
        else:
            most_key = most_q = ""
            most_count = 0
        result.append({
            "date": d,
            "count": total,
            "most_frequent_question": most_q,
            "most_frequent_count": most_count,
        })
    result.reverse()
    return result


def get_questions_by_week(
    subject: str,
    days: int = 30,
) -> List[Dict[str, Any]]:
    """
    Retorna, para cada semana no período, a quantidade de perguntas e a dúvida mais frequente.
    A semana começa na segunda-feira.
    Formato: [{week_start, week_end, label, count, most_frequent_question, most_frequent_count}]
    """
    questions = get_questions_by_subject(subject, limit=5000, days=days)

    today = datetime.now().date()
    period_start = today - timedelta(days=max(days - 1, 0))
    first_week_start = period_start - timedelta(days=period_start.weekday())
    current_week_start = today - timedelta(days=today.weekday())

    by_week: Dict[str, Dict[str, int]] = defaultdict(lambda: {})
    representatives: Dict[str, str] = {}

    for q in questions:
        text = (q.get("question") or "").strip()
        ts = q.get("timestamp", "")
        if not text or not ts:
            continue
        try:
            dt = datetime.fromtimestamp(int(ts)).date()
        except (ValueError, TypeError):
            continue

        week_start = dt - timedelta(days=dt.weekday())
        week_key = week_start.strftime("%Y-%m-%d")
        key = text.lower().strip()
        by_week[week_key][key] = by_week[week_key].get(key, 0) + 1
        if key not in representatives or len(text) > len(representatives.get(key, "")):
            representatives[key] = text

    result = []
    cursor = first_week_start
    while cursor <= current_week_start:
        week_key = cursor.strftime("%Y-%m-%d")
        week_end = min(cursor + timedelta(days=6), today)
        week_counts = by_week.get(week_key, {})
        total = sum(week_counts.values())
        if week_counts:
            most_key = max(week_counts, key=week_counts.get)
            most_count = week_counts[most_key]
            most_q = representatives.get(most_key, most_key)
        else:
            most_q = ""
            most_count = 0
        result.append({
            "week_start": week_key,
            "week_end": week_end.strftime("%Y-%m-%d"),
            "label": f"{cursor.strftime('%d/%m')} - {week_end.strftime('%d/%m')}",
            "count": total,
            "most_frequent_question": most_q,
            "most_frequent_count": most_count,
        })
        cursor += timedelta(days=7)

    return result
