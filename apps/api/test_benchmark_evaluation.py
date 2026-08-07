import asyncio
import json
from pathlib import Path

from fastapi.testclient import TestClient

from app.main import app
from evaluation.benchmark.loader import BENCHMARK_CATEGORIES, load_benchmark_dataset
from evaluation.metrics.error_analysis import analyze_errors
from evaluation.metrics.metrics import compute_metrics
from evaluation.metrics.run_comparison import compare_run_reports
from evaluation.persistence.benchmark_store import BenchmarkStore
from evaluation.runner.benchmark_runner import BenchmarkRunner


def test_dataset_loader_reads_versioned_categorized_gold_standard():
    dataset = load_benchmark_dataset("evaluation/benchmark/dataset")

    assert dataset["benchmark_version"] == "benchmark_dok_v1"
    assert BENCHMARK_CATEGORIES == [
        "dok1",
        "dok2",
        "dok3",
        "dok4",
        "ambiguous",
        "compound",
        "insufficient_context",
        "adversarial",
    ]
    assert dataset["cases"]
    first_case = dataset["cases"][0]
    assert {
        "case_id",
        "question",
        "subject",
        "topic",
        "context",
        "expected_dok",
        "expected_rationale",
        "classification_status",
        "source",
        "difficulty",
        "tags",
        "category",
    }.issubset(first_case)


def test_metrics_include_accuracy_macro_f1_confusion_and_calibration():
    results = [
        {"expected_dok": 1, "predicted_dok": 1, "confidence": 0.91, "correct": True},
        {"expected_dok": 2, "predicted_dok": 3, "confidence": 0.82, "correct": False},
        {"expected_dok": 3, "predicted_dok": 2, "confidence": 0.44, "correct": False},
        {"expected_dok": 4, "predicted_dok": None, "confidence": 0.0, "correct": False},
    ]

    metrics = compute_metrics(results)

    assert metrics["accuracy"] == 0.25
    assert metrics["coverage"] == 0.75
    assert set(metrics["per_dok"]) == {"1", "2", "3", "4"}
    assert metrics["confusion_matrix"]["labels"] == [1, 2, 3, 4]
    assert metrics["confusion_matrix"]["matrix"][0] == [1, 0, 0, 0]
    assert metrics["comparison_summary"]["underestimated"] == 1
    assert metrics["comparison_summary"]["overestimated"] == 1
    assert metrics["confidence_calibration"]["high"]["total"] == 2
    assert metrics["weighted_f1"] == 0.25
    assert metrics["normalized_confusion_matrix"]["matrix"][0] == [1.0, 0.0, 0.0, 0.0]


def test_primary_metrics_exclude_special_case_categories():
    results = [
        {"expected_dok": 1, "predicted_dok": 1, "confidence": 0.9, "correct": True, "classification_status": "classifiable"},
        {"expected_dok": 3, "predicted_dok": 2, "confidence": 0.4, "correct": False, "classification_status": "compound"},
        {"expected_dok": 1, "predicted_dok": 2, "confidence": 0.4, "correct": False, "classification_status": "adversarial"},
    ]

    metrics = compute_metrics(results)

    assert metrics["classifiable_cases"] == 1
    assert metrics["special_case_count"] == 2
    assert metrics["accuracy"] == 1.0


def test_error_analysis_groups_incorrect_cases_by_research_dimensions():
    results = [
        {
            "case_id": "DOK3-001",
            "question": "Analise duas estrategias e justifique a melhor.",
            "subject": "CALCULO_I",
            "topic": "Otimizacao",
            "category": "dok3",
            "expected_dok": 3,
            "predicted_dok": 2,
            "confidence": 0.35,
            "correct": False,
            "comparison": "underestimated",
        },
        {
            "case_id": "DOK4-001",
            "question": "Desenvolva uma investigacao ao longo do semestre.",
            "subject": "CALCULO_NUMERICO",
            "topic": "Metodos numericos",
            "category": "dok4",
            "expected_dok": 4,
            "predicted_dok": 2,
            "confidence": 0.35,
            "correct": False,
            "comparison": "underestimated",
        },
    ]

    analysis = analyze_errors(results)

    assert analysis["total_errors"] == 2
    assert analysis["by_expected_dok"]["3"] == 1
    assert analysis["by_subject"]["CALCULO_I"] == 1
    assert analysis["by_topic"]["Otimizacao"] == 1
    assert analysis["by_strategy"]["underestimated"] == 2
    assert analysis["low_confidence_errors"] == 2
    assert analysis["by_verb"]["analise"] == 1


def test_runner_calls_classifier_and_persists_run_reports(tmp_path):
    async def fake_classifier(question, subject=None):
        class Result:
            level = 2
            confidence = 0.77
            source = "fake"
            rationale = "Classificacao fake para teste."
            methodology_version = "methodology-test"
            prompt_version = "prompt-test"
            classifier_model = "model-test"

        return Result()

    runner = BenchmarkRunner(
        dataset_path=Path("evaluation/benchmark/dataset"),
        output_root=tmp_path,
        classifier=fake_classifier,
        lumia_version="test-lumia",
    )

    run = asyncio.run(runner.run())
    run_dir = tmp_path / "runs" / run["run_id"]

    assert run["benchmark_version"] == "benchmark_dok_v1"
    assert run["results"]
    assert run["results"][0]["predicted_dok"] == 2
    assert (run_dir / "benchmark_report.json").exists()
    assert (run_dir / "benchmark_report.md").exists()
    assert (run_dir / "metrics.json").exists()
    assert json.loads((tmp_path / "latest.json").read_text(encoding="utf-8"))["run"]["run_id"] == run["run_id"]
    store = BenchmarkStore(tmp_path / "benchmark.sqlite3")
    assert store.get_run(run["run_id"])["run"]["run_id"] == run["run_id"]
    assert store.list_runs()[0]["run_id"] == run["run_id"]


def test_benchmark_store_persists_and_compares_run_history(tmp_path):
    store = BenchmarkStore(tmp_path / "benchmark.sqlite3")
    base = {
        "run": {
            "run_id": "base",
            "benchmark_version": "benchmark_dok_v1",
            "model": "model-a",
            "methodology_version": "method",
            "prompt_version": "prompt",
            "lumia_version": "v1",
            "timestamp": 1.0,
            "duration_seconds": 1.0,
            "dataset_hash": "hash-a",
            "git_commit": "abc",
        },
        "metrics": {"accuracy": 0.5, "macro_f1": 0.4, "weighted_f1": 0.45, "coverage": 1.0},
        "error_analysis": {"total_errors": 1},
        "results": [{"case_id": "A", "expected_dok": 1, "predicted_dok": 1, "correct": True}],
    }
    candidate = {
        "run": {**base["run"], "run_id": "candidate", "model": "model-b", "timestamp": 2.0},
        "metrics": {"accuracy": 0.75, "macro_f1": 0.6, "weighted_f1": 0.65, "coverage": 1.0},
        "error_analysis": {"total_errors": 0},
        "results": [{"case_id": "A", "expected_dok": 1, "predicted_dok": 2, "correct": False}],
    }

    store.save_report(base)
    store.save_report(candidate)

    comparison = compare_run_reports(store.get_run("base"), store.get_run("candidate"))

    assert [run["run_id"] for run in store.list_runs()] == ["candidate", "base"]
    assert comparison["metric_deltas"]["accuracy"] == 0.25
    assert comparison["changed_cases"][0]["case_id"] == "A"


def test_benchmark_dashboard_api_returns_latest_report(tmp_path, monkeypatch):
    report = {
        "run": {"run_id": "run-test", "benchmark_version": "benchmark_dok_v1"},
        "metrics": {"accuracy": 1.0, "macro_f1": 1.0, "coverage": 1.0},
        "results": [],
    }
    tmp_path.joinpath("latest.json").write_text(json.dumps(report), encoding="utf-8")
    monkeypatch.setattr("app.routes.benchmark.BENCHMARK_REPORT_ROOT", tmp_path)
    monkeypatch.setattr("app.routes.benchmark.BENCHMARK_STORE_PATH", tmp_path / "benchmark.sqlite3")

    response = TestClient(app).get("/api/benchmark/runs/latest")

    assert response.status_code == 200
    assert response.json()["run"]["run_id"] == "run-test"


def test_benchmark_api_lists_details_and_compares_runs(tmp_path, monkeypatch):
    store = BenchmarkStore(tmp_path / "benchmark.sqlite3")
    base = {
        "run": {
            "run_id": "base",
            "benchmark_version": "benchmark_dok_v1",
            "model": "model-a",
            "methodology_version": "method",
            "prompt_version": "prompt",
            "lumia_version": "v1",
            "timestamp": 1.0,
            "duration_seconds": 1.0,
        },
        "metrics": {"accuracy": 0.5, "macro_f1": 0.4, "weighted_f1": 0.4, "coverage": 1.0},
        "error_analysis": {"total_errors": 1},
        "results": [],
    }
    candidate = {
        "run": {**base["run"], "run_id": "candidate", "timestamp": 2.0},
        "metrics": {"accuracy": 0.75, "macro_f1": 0.5, "weighted_f1": 0.5, "coverage": 1.0},
        "error_analysis": {"total_errors": 0},
        "results": [],
    }
    store.save_report(base)
    store.save_report(candidate)
    monkeypatch.setattr("app.routes.benchmark.BENCHMARK_STORE_PATH", tmp_path / "benchmark.sqlite3")
    monkeypatch.setattr("app.routes.benchmark.BENCHMARK_REPORT_ROOT", tmp_path)

    client = TestClient(app)

    assert client.get("/api/benchmark/runs").json()["runs"][0]["run_id"] == "candidate"
    assert client.get("/api/benchmark/runs/base").json()["run"]["run_id"] == "base"
    comparison = client.get("/api/benchmark/runs/compare?base_run_id=base&candidate_run_id=candidate").json()
    assert comparison["metric_deltas"]["accuracy"] == 0.25


def test_benchmark_report_export_uses_store_latest_when_file_is_absent(tmp_path, monkeypatch):
    store = BenchmarkStore(tmp_path / "benchmark.sqlite3")
    payload = {
        "run": {
            "run_id": "stored",
            "benchmark_version": "benchmark_dok_v1",
            "model": "model",
            "methodology_version": "method",
            "prompt_version": "prompt",
            "lumia_version": "v1",
            "timestamp": 1.0,
            "duration_seconds": 1.0,
        },
        "metrics": {"accuracy": 1.0, "macro_f1": 1.0, "weighted_f1": 1.0, "coverage": 1.0},
        "error_analysis": {"total_errors": 0},
        "results": [],
    }
    store.save_report(payload)
    monkeypatch.setattr("app.routes.benchmark.BENCHMARK_STORE_PATH", tmp_path / "benchmark.sqlite3")
    monkeypatch.setattr("app.routes.benchmark.BENCHMARK_REPORT_ROOT", tmp_path / "missing")

    response = TestClient(app).get("/api/benchmark/reports/latest")

    assert response.status_code == 200
    assert response.json()["run"]["run_id"] == "stored"
