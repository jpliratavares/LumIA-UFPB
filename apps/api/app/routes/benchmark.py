"""Benchmark DOK dashboard routes."""
import json
import sys
from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import Response

_REPO_ROOT = Path(__file__).resolve().parents[4]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

try:
    from evaluation.metrics.run_comparison import compare_run_reports
    from evaluation.persistence.benchmark_store import BenchmarkStore
except ModuleNotFoundError:
    compare_run_reports = None
    BenchmarkStore = None


def _find_project_root() -> Path:
    candidates = [Path(__file__).resolve(), Path.cwd().resolve()]
    for candidate in candidates:
        for parent in [candidate, *candidate.parents]:
            if (parent / "evaluation" / "benchmark").exists():
                return parent
    return Path(__file__).resolve().parents[4]


PROJECT_ROOT = _find_project_root()
BENCHMARK_REPORT_ROOT = PROJECT_ROOT / "evaluation" / "reports"
BENCHMARK_STORE_PATH = BENCHMARK_REPORT_ROOT / "benchmark.sqlite3"
router = APIRouter(prefix="/api/benchmark", tags=["benchmark"])


def _latest_report_path() -> Path:
    return BENCHMARK_REPORT_ROOT / "latest.json"


def _store() -> BenchmarkStore:
    if BenchmarkStore is None:
        raise HTTPException(status_code=503, detail="Infraestrutura de benchmark nao disponivel neste ambiente.")
    return BenchmarkStore(BENCHMARK_STORE_PATH)


@router.get("/runs")
def list_benchmark_runs():
    return {"runs": _store().list_runs()}


@router.get("/runs/latest")
def get_latest_benchmark_run():
    stored = _store().latest_run()
    if stored:
        return stored
    path = _latest_report_path()
    if not path.exists():
        raise HTTPException(status_code=404, detail="Nenhuma execucao de benchmark encontrada.")
    return json.loads(path.read_text(encoding="utf-8"))


@router.get("/runs/compare")
def compare_benchmark_runs(base_run_id: str, candidate_run_id: str):
    base = _store().get_run(base_run_id)
    candidate = _store().get_run(candidate_run_id)
    if not base or not candidate:
        raise HTTPException(status_code=404, detail="Execucao de benchmark nao encontrada.")
    if compare_run_reports is None:
        raise HTTPException(status_code=503, detail="Comparacao de benchmark nao disponivel neste ambiente.")
    return compare_run_reports(base, candidate)


@router.get("/runs/{run_id}")
def get_benchmark_run(run_id: str):
    run = _store().get_run(run_id)
    if not run:
        raise HTTPException(status_code=404, detail="Execucao de benchmark nao encontrada.")
    return run


@router.get("/reports/latest")
def export_latest_benchmark_report():
    stored = _store().latest_run()
    if stored:
        content = json.dumps(stored, ensure_ascii=False, indent=2)
        return Response(
            content=content,
            media_type="application/json",
            headers={"Content-Disposition": 'attachment; filename="benchmark_report.json"'},
        )
    path = _latest_report_path()
    if not path.exists():
        raise HTTPException(status_code=404, detail="Nenhuma execucao de benchmark encontrada.")
    return Response(
        content=path.read_text(encoding="utf-8"),
        media_type="application/json",
        headers={"Content-Disposition": 'attachment; filename="benchmark_report.json"'},
    )
