"""Synthetic round trip for disposable CI volumes only. Run from apps/api."""
import os
import sqlite3
import sys
from pathlib import Path

import chromadb
import httpx


def main(mode):
    if os.getenv("LUMIA_SMOKE_TEST") != "1" or mode not in {"write", "read"}:
        raise SystemExit("Only run on disposable CI volumes")
    url = "http://127.0.0.1:8000"
    for path, status in [("/health", "ok"), ("/readyz", "ready")]:
        response = httpx.get(url + path, timeout=5, trust_env=False)
        response.raise_for_status()
        assert response.json()["status"] == status

    client = chromadb.HttpClient(host=os.environ["CHROMA_HOST"], port=int(os.environ["CHROMA_PORT"]))
    name = "lumia-ci-test"
    path = Path(os.environ["DATA_DIR"]) / "learning.sqlite3"
    with sqlite3.connect(path.as_uri() + "?mode=rw", uri=True) as db:
        db.execute("SELECT 1 FROM students LIMIT 1")
        if mode == "write":
            db.execute("CREATE TABLE ci_probe (value TEXT)")
            db.execute("INSERT INTO ci_probe VALUES ('synthetic')")
            collection = client.create_collection(name, embedding_function=None)
            collection.add(ids=["a", "b"], embeddings=[[1., 0.], [0., 1.]])
        assert db.execute("SELECT value FROM ci_probe").fetchall() == [("synthetic",)]
        collection = client.get_collection(name, embedding_function=None)
        assert collection.query(query_embeddings=[[1., 0.]], n_results=1)["ids"] == [["a"]]
    print("OK", mode, "API, SQLite, ChromaDB")


if __name__ == "__main__":
    main(sys.argv[1])
