from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any


class BenchmarkStore:
    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)

    def _connect(self) -> sqlite3.Connection:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(self.db_path)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA busy_timeout = 5000")
        connection.execute("PRAGMA journal_mode = WAL")
        self.init_store(connection)
        return connection

    def init_store(self, connection: sqlite3.Connection | None = None) -> None:
        owns_connection = connection is None
        conn = connection or sqlite3.connect(self.db_path)
        try:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS benchmark_runs (
                    run_id TEXT PRIMARY KEY,
                    benchmark_version TEXT NOT NULL,
                    model TEXT NOT NULL,
                    methodology_version TEXT NOT NULL,
                    prompt_version TEXT,
                    lumia_version TEXT NOT NULL,
                    timestamp REAL NOT NULL,
                    duration_seconds REAL NOT NULL,
                    dataset_hash TEXT,
                    git_commit TEXT,
                    metrics_json TEXT NOT NULL,
                    error_analysis_json TEXT NOT NULL,
                    report_json TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS benchmark_results (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    run_id TEXT NOT NULL REFERENCES benchmark_runs(run_id) ON DELETE CASCADE,
                    case_id TEXT NOT NULL,
                    expected_dok INTEGER,
                    predicted_dok INTEGER,
                    correct INTEGER NOT NULL CHECK (correct IN (0, 1)),
                    confidence REAL NOT NULL,
                    comparison TEXT NOT NULL,
                    result_json TEXT NOT NULL,
                    UNIQUE(run_id, case_id)
                )
                """
            )
            conn.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_benchmark_runs_timestamp
                ON benchmark_runs(timestamp DESC)
                """
            )
            conn.commit()
        finally:
            if owns_connection:
                conn.close()

    def save_report(self, payload: dict[str, Any]) -> None:
        run = payload["run"]
        metrics = payload.get("metrics", {})
        error_analysis = payload.get("error_analysis", {})
        results = payload.get("results", [])
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO benchmark_runs (
                    run_id, benchmark_version, model, methodology_version,
                    prompt_version, lumia_version, timestamp, duration_seconds,
                    dataset_hash, git_commit, metrics_json, error_analysis_json, report_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    run["run_id"],
                    run["benchmark_version"],
                    run.get("model") or "unknown",
                    run.get("methodology_version") or "unknown",
                    run.get("prompt_version"),
                    run.get("lumia_version") or "unknown",
                    float(run.get("timestamp") or 0.0),
                    float(run.get("duration_seconds") or 0.0),
                    run.get("dataset_hash"),
                    run.get("git_commit"),
                    json.dumps(metrics, ensure_ascii=False),
                    json.dumps(error_analysis, ensure_ascii=False),
                    json.dumps(payload, ensure_ascii=False),
                ),
            )
            conn.execute("DELETE FROM benchmark_results WHERE run_id = ?", (run["run_id"],))
            for result in results:
                conn.execute(
                    """
                    INSERT INTO benchmark_results (
                        run_id, case_id, expected_dok, predicted_dok, correct,
                        confidence, comparison, result_json
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        run["run_id"],
                        result["case_id"],
                        result.get("expected_dok"),
                        result.get("predicted_dok"),
                        1 if result.get("correct") else 0,
                        float(result.get("confidence") or 0.0),
                        result.get("comparison") or "inconclusive",
                        json.dumps(result, ensure_ascii=False),
                    ),
                )
            conn.commit()

    def list_runs(self) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT run_id, benchmark_version, model, methodology_version,
                       prompt_version, lumia_version, timestamp, duration_seconds,
                       dataset_hash, git_commit, metrics_json, error_analysis_json
                FROM benchmark_runs
                ORDER BY timestamp DESC, run_id DESC
                """
            ).fetchall()
        runs: list[dict[str, Any]] = []
        for row in rows:
            run = dict(row)
            run["metrics"] = json.loads(run.pop("metrics_json"))
            run["error_analysis"] = json.loads(run.pop("error_analysis_json"))
            runs.append(run)
        return runs

    def get_run(self, run_id: str) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT report_json FROM benchmark_runs WHERE run_id = ?",
                (run_id,),
            ).fetchone()
        return json.loads(row["report_json"]) if row else None

    def latest_run(self) -> dict[str, Any] | None:
        runs = self.list_runs()
        return self.get_run(runs[0]["run_id"]) if runs else None
