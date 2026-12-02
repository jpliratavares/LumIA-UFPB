#!/usr/bin/env python3
"""Importa seeds do benchmark LumIA para CSV de treino."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EVALUATION_ROOT = ROOT.parent
DEFAULT_BENCHMARK = (EVALUATION_ROOT / "benchmark" / "dataset").resolve()

sys.path.insert(0, str(ROOT / "src"))

from dok_lab.data import load_lumia_benchmark_seeds, write_train_csv  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Prepara CSV a partir do benchmark LumIA.")
    parser.add_argument(
        "--benchmark-dir",
        type=Path,
        default=DEFAULT_BENCHMARK,
        help=f"Pasta do dataset de benchmark (default: {DEFAULT_BENCHMARK})",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=ROOT / "data" / "processed" / "train.csv",
        help="CSV de saída",
    )
    args = parser.parse_args()

    benchmark_dir = args.benchmark_dir.resolve()
    if not benchmark_dir.is_dir():
        print(f"Benchmark não encontrado: {benchmark_dir}", file=sys.stderr)
        return 1

    rows = load_lumia_benchmark_seeds(benchmark_dir)
    write_train_csv(rows, args.output)
    print(f"Exportados {len(rows)} casos para {args.output}")
    if len(rows) < 32:
        print(
            "Aviso: poucos exemplos para treino robusto. "
            "Amplie data/raw com anotações humanas antes de confiar em métricas.",
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())