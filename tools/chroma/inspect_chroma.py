"""Inspect ChromaDB collections and print operational summary."""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime

import chromadb


def _fmt_range(min_ts: int | None, max_ts: int | None) -> str:
    if min_ts is None or max_ts is None:
        return "-"
    return f"{datetime.fromtimestamp(min_ts).isoformat()} -> {datetime.fromtimestamp(max_ts).isoformat()}"


def inspect(host: str, port: int, sample_limit: int) -> None:
    client = chromadb.HttpClient(host=host, port=port)
    cols = client.list_collections()
    print(f"collections={len(cols)}")

    for c in cols:
        coll = client.get_collection(c.name)
        count = coll.count()
        print(f"\n- {c.name}: {count}")
        if count == 0:
            continue

        sample = coll.get(limit=min(sample_limit, count), include=["documents", "metadatas"])
        metas = sample.get("metadatas") or []
        docs = sample.get("documents") or []

        key_counter = Counter()
        subjects = Counter()
        top_questions = Counter()
        min_ts = None
        max_ts = None

        for doc, meta in zip(docs, metas):
            if not meta:
                continue
            key_counter.update(meta.keys())

            subj = meta.get("subject")
            if subj:
                subjects[subj] += 1

            question = (doc or "").strip().lower()
            if question:
                top_questions[question] += 1

            ts = meta.get("timestamp")
            if ts:
                try:
                    ts_i = int(ts)
                    min_ts = ts_i if min_ts is None else min(min_ts, ts_i)
                    max_ts = ts_i if max_ts is None else max(max_ts, ts_i)
                except (TypeError, ValueError):
                    pass

        print("  metadata_keys:", ", ".join(sorted(key_counter)) if key_counter else "(none)")
        if subjects:
            print("  sample_subjects:", ", ".join(f"{k}:{v}" for k, v in subjects.most_common(5)))
        if top_questions:
            print("  sample_top_questions:", ", ".join(f"{k} ({v})" for k, v in top_questions.most_common(5)))
        print("  sample_time_range:", _fmt_range(min_ts, max_ts))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", default="localhost")
    parser.add_argument("--port", type=int, default=8001)
    parser.add_argument("--sample-limit", type=int, default=200)
    args = parser.parse_args()
    inspect(args.host, args.port, args.sample_limit)


if __name__ == "__main__":
    main()
