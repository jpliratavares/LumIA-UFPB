from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import subprocess
import time
import uuid
from pathlib import Path
from typing import Any, Awaitable, Callable

from app.config import GROQ_MODEL
from app.prompts.dok import DOK_PROMPT_VERSION
from app.services.dok_service import DOK_METHODOLOGY_VERSION, classify_dok
from evaluation.benchmark.loader import load_benchmark_dataset
from evaluation.metrics.error_analysis import analyze_errors
from evaluation.metrics.metrics import compute_metrics
from evaluation.persistence.benchmark_store import BenchmarkStore
from evaluation.reports.report_generator import build_report_payload, persist_reports


Classifier = Callable[[str, str | None], Awaitable[Any]]
DEFAULT_DATASET_PATH = Path("evaluation/benchmark/dataset")
DEFAULT_OUTPUT_ROOT = Path("evaluation/reports")
DEFAULT_STORE_PATH = DEFAULT_OUTPUT_ROOT / "benchmark.sqlite3"


class BenchmarkRunner:
    def __init__(
        self,
        dataset_path: Path = DEFAULT_DATASET_PATH,
        output_root: Path = DEFAULT_OUTPUT_ROOT,
        classifier: Classifier = classify_dok,
        lumia_version: str = "local",
        store_path: Path | None = None,
    ) -> None:
        self.dataset_path = dataset_path
        self.output_root = output_root
        self.classifier = classifier
        self.lumia_version = lumia_version
        self.store_path = store_path or output_root / "benchmark.sqlite3"

    async def _classify_case(self, case: dict[str, Any]) -> dict[str, Any]:
        trace_id = str(uuid.uuid4())
        start = time.perf_counter()
        result = await self.classifier(case["question"], case.get("subject"))
        execution_time = time.perf_counter() - start
        expected = case.get("expected_dok")
        predicted = result.level

        return {
            "case_id": case["case_id"],
            "question": case["question"],
            "category": case["category"],
            "subject": case.get("subject"),
            "topic": case.get("topic"),
            "classification_status": case["classification_status"],
            "synthetic": case.get("synthetic"),
            "human_validated": case.get("human_validated"),
            "observations": case.get("observations"),
            "expected_dok": expected,
            "predicted_dok": predicted,
            "confidence": result.confidence,
            "classification_source": result.source,
            "rationale": result.rationale,
            "expected_rationale": case["expected_rationale"],
            "classifier_methodology_version": getattr(result, "methodology_version", None),
            "classifier_prompt_version": getattr(result, "prompt_version", None),
            "classifier_model": getattr(result, "classifier_model", None),
            "execution_time": round(execution_time, 6),
            "trace_id": trace_id,
            "correct": expected == predicted if expected in {1, 2, 3, 4} else False,
            "difference": predicted - expected if expected in {1, 2, 3, 4} and predicted in {1, 2, 3, 4} else None,
            "comparison": self._comparison(expected, predicted),
        }

    @staticmethod
    def _comparison(expected: int | None, predicted: int | None) -> str:
        if expected not in {1, 2, 3, 4} or predicted not in {1, 2, 3, 4}:
            return "inconclusive"
        if predicted == expected:
            return "exact"
        if predicted < expected:
            return "underestimated"
        return "overestimated"

    async def run(self) -> dict[str, Any]:
        dataset = load_benchmark_dataset(self.dataset_path)
        run_id = f"dok-{time.strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:8]}"
        started = time.time()
        results = [await self._classify_case(case) for case in dataset["cases"]]
        duration = time.time() - started
        metrics = compute_metrics(results)
        error_analysis = analyze_errors(results)
        run = {
            "run_id": run_id,
            "benchmark_version": dataset["benchmark_version"],
            "model": GROQ_MODEL,
            "methodology_version": DOK_METHODOLOGY_VERSION,
            "prompt_version": DOK_PROMPT_VERSION,
            "lumia_version": self.lumia_version,
            "timestamp": started,
            "duration_seconds": round(duration, 6),
            "dataset_hash": _dataset_hash(dataset),
            "git_commit": _git_commit(),
            "results": results,
            "metrics": metrics,
            "error_analysis": error_analysis,
        }
        payload = build_report_payload(
            {key: value for key, value in run.items() if key not in {"results", "metrics", "error_analysis"}},
            metrics,
            results,
            error_analysis,
        )
        run_dir = self.output_root / "runs" / run_id
        persist_reports(run_dir, payload)
        BenchmarkStore(self.store_path).save_report(payload)
        self.output_root.mkdir(parents=True, exist_ok=True)
        (self.output_root / "latest.json").write_text(
            json.dumps(payload, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        return run


def _dataset_hash(dataset: dict[str, Any]) -> str:
    case_data = json.dumps(dataset["cases"], ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(case_data.encode("utf-8")).hexdigest()


def _git_commit() -> str | None:
    try:
        result = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            text=True,
            capture_output=True,
            timeout=5,
            check=True,
        )
        return result.stdout.strip()
    except Exception:
        return None


def main() -> None:
    parser = argparse.ArgumentParser(description="Executa o Benchmark DOK v1 da LumIA.")
    parser.add_argument("--dataset", default=str(DEFAULT_DATASET_PATH))
    parser.add_argument("--output-root", default=str(DEFAULT_OUTPUT_ROOT))
    parser.add_argument("--store", default=str(DEFAULT_STORE_PATH))
    parser.add_argument("--lumia-version", default="local")
    args = parser.parse_args()

    runner = BenchmarkRunner(
        dataset_path=Path(args.dataset),
        output_root=Path(args.output_root),
        lumia_version=args.lumia_version,
        store_path=Path(args.store),
    )
    run = asyncio.run(runner.run())
    print(f"Benchmark run salvo: {run['run_id']}")


if __name__ == "__main__":
    main()
