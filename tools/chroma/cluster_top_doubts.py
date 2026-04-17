"""Cluster top doubts from lumia_questions and export markdown report."""
from __future__ import annotations

import argparse
import re
import unicodedata
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime
from typing import List

import chromadb
import numpy as np


@dataclass
class QuestionRow:
    id: str
    text: str
    normalized: str
    frequency: int


def normalize_question(text: str) -> str:
    base = (text or "").strip().lower()
    base = unicodedata.normalize("NFD", base)
    base = "".join(ch for ch in base if unicodedata.category(ch) != "Mn")
    base = re.sub(r"[^a-z0-9\s]", " ", base)
    base = re.sub(r"\s+", " ", base).strip()
    return base


def fetch_questions(host: str, port: int, subject: str, days: int, limit: int) -> List[str]:
    client = chromadb.HttpClient(host=host, port=port)
    coll = client.get_collection("lumia_questions")
    res = coll.get(where={"subject": {"$eq": subject}}, include=["documents", "metadatas"], limit=limit)

    min_ts = int(datetime.now().timestamp()) - days * 24 * 60 * 60
    out: List[str] = []
    for doc, meta in zip(res.get("documents") or [], res.get("metadatas") or []):
        if not doc:
            continue
        if days > 0 and meta and meta.get("timestamp"):
            try:
                if int(meta["timestamp"]) < min_ts:
                    continue
            except (TypeError, ValueError):
                pass
        out.append(doc.strip())
    return out


def aggregate_variations(questions: List[str]) -> List[QuestionRow]:
    by_norm = Counter(normalize_question(q) for q in questions if q.strip())
    representative: dict[str, str] = {}
    for q in questions:
        nq = normalize_question(q)
        if not nq:
            continue
        cur = representative.get(nq, "")
        if len(q) > len(cur):
            representative[nq] = q
    return [
        QuestionRow(id=f"q_{i}", text=representative[nq], normalized=nq, frequency=freq)
        for i, (nq, freq) in enumerate(by_norm.items())
    ]


def cluster_questions(rows: List[QuestionRow], model_name: str, top_k: int) -> list[dict]:
    if not rows:
        return []

    from sentence_transformers import SentenceTransformer

    model = SentenceTransformer(model_name)
    texts = [r.text for r in rows]
    embeddings = model.encode(texts, convert_to_numpy=True, normalize_embeddings=True)

    labels = None
    n = len(rows)
    try:
        from sklearn.cluster import HDBSCAN

        clusterer = HDBSCAN(min_cluster_size=max(2, n // 12), min_samples=1)
        labels = clusterer.fit_predict(embeddings)
        labels = np.array([0 if int(l) < 0 else int(l) for l in labels])
    except Exception:
        from sklearn.cluster import AgglomerativeClustering

        n_clusters = min(10, max(1, n // 2))
        labels = AgglomerativeClustering(n_clusters=n_clusters, linkage="average").fit_predict(embeddings)

    grouped: dict[int, list[QuestionRow]] = defaultdict(list)
    for i, row in enumerate(rows):
        grouped[int(labels[i])].append(row)

    clusters = []
    for cid, members in grouped.items():
        total = sum(m.frequency for m in members)
        rep = max(members, key=lambda m: m.frequency)
        clusters.append(
            {
                "cluster_id": cid,
                "label": rep.text,
                "count": total,
                "members": sorted(members, key=lambda x: x.frequency, reverse=True),
            }
        )

    clusters.sort(key=lambda x: x["count"], reverse=True)
    return clusters[:top_k]


def fast_clusters(rows: List[QuestionRow], top_k: int) -> list[dict]:
    clusters = []
    for i, row in enumerate(sorted(rows, key=lambda x: x.frequency, reverse=True)):
        clusters.append(
            {
                "cluster_id": i,
                "label": row.text,
                "count": row.frequency,
                "members": [row],
            }
        )
    return clusters[:top_k]


def write_report(path: str, subject: str, days: int, total_questions: int, unique_norm: int, clusters: list[dict]) -> None:
    lines = [
        f"# Top Duvidas Clusterizadas - {subject}",
        "",
        f"- Periodo: ultimos {days} dias",
        f"- Perguntas brutas: {total_questions}",
        f"- Perguntas normalizadas unicas: {unique_norm}",
        f"- Clusters no top: {len(clusters)}",
        "",
        "## Ranking por cluster",
        "",
    ]

    for idx, c in enumerate(clusters, start=1):
        lines.append(f"### {idx}. {c['label']} ({c['count']} ocorrencias)")
        lines.append("")
        for m in c["members"][:8]:
            lines.append(f"- {m.text} ({m.frequency}x)")
        lines.append("")

    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", default="localhost")
    parser.add_argument("--port", type=int, default=8001)
    parser.add_argument("--subject", required=True)
    parser.add_argument("--days", type=int, default=30)
    parser.add_argument("--limit", type=int, default=5000)
    parser.add_argument("--top-k", type=int, default=10)
    parser.add_argument("--model", default="sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2")
    parser.add_argument("--fast", action="store_true", help="Use only normalized frequency (no embeddings)")
    parser.add_argument("--out", default="docs/reports/top_duvidas_clusterizadas.md")
    args = parser.parse_args()

    questions = fetch_questions(args.host, args.port, args.subject, args.days, args.limit)
    rows = aggregate_variations(questions)
    clusters = fast_clusters(rows, args.top_k) if args.fast else cluster_questions(rows, args.model, args.top_k)
    write_report(args.out, args.subject, args.days, len(questions), len(rows), clusters)

    print(f"subject={args.subject}")
    print(f"total_questions={len(questions)}")
    print(f"unique_normalized={len(rows)}")
    print(f"report={args.out}")


if __name__ == "__main__":
    main()
