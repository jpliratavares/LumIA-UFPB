"""Selective cleanup for lumia_questions collection with dry-run mode."""
from __future__ import annotations

import argparse
from datetime import datetime

import chromadb


def _to_ts(date_str: str | None) -> int | None:
    if not date_str:
        return None
    dt = datetime.strptime(date_str, "%Y-%m-%d")
    return int(dt.timestamp())


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", default="localhost")
    parser.add_argument("--port", type=int, default=8001)
    parser.add_argument("--subject", default=None, help="Filter by exact subject")
    parser.add_argument("--from-date", default=None, help="YYYY-MM-DD")
    parser.add_argument("--to-date", default=None, help="YYYY-MM-DD")
    parser.add_argument("--limit", type=int, default=10000)
    parser.add_argument("--apply", action="store_true", help="Actually execute delete")
    args = parser.parse_args()

    min_ts = _to_ts(args.from_date)
    max_ts = _to_ts(args.to_date)

    client = chromadb.HttpClient(host=args.host, port=args.port)
    coll = client.get_collection("lumia_questions")
    res = coll.get(include=["metadatas", "documents"], limit=args.limit)

    ids = res.get("ids") or []
    metas = res.get("metadatas") or []

    selected_ids: list[str] = []
    for qid, meta in zip(ids, metas):
        if not meta:
            continue
        if args.subject and meta.get("subject") != args.subject:
            continue

        ts_raw = meta.get("timestamp")
        ts_val = None
        if ts_raw:
            try:
                ts_val = int(ts_raw)
            except (TypeError, ValueError):
                ts_val = None

        if min_ts is not None and (ts_val is None or ts_val < min_ts):
            continue
        if max_ts is not None and (ts_val is None or ts_val > max_ts + 86399):
            continue

        selected_ids.append(qid)

    print(f"candidates={len(selected_ids)}")
    print(f"mode={'APPLY' if args.apply else 'DRY-RUN'}")
    if selected_ids:
        print("preview_ids=", selected_ids[:10])

    if args.apply and selected_ids:
        coll.delete(ids=selected_ids)
        print(f"deleted={len(selected_ids)}")


if __name__ == "__main__":
    main()
