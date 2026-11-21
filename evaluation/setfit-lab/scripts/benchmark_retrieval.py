#!/usr/bin/env python3
"""Measure retrieval cost on a deterministic generated history, without DOK metrics."""
import argparse
import json
import platform
from pathlib import Path
from statistics import median
import sys
from time import perf_counter
import tracemalloc

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from dok_lab.context_guardrail import ContextIndex, Interaction, select_context


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--turns", type=int, default=10000)
    parser.add_argument("--queries", type=int, default=200)
    args = parser.parse_args()
    if min(args.turns, args.queries) < 1:
        parser.error("Use positive counts")

    tracemalloc.start()
    index = ContextIndex()
    started = perf_counter()
    for n in range(args.turns):
        index.add(Interaction(str(n), f"Calculei o parâmetro termo{n} usando álgebra.", "student", "bench", n))
    build_seconds = perf_counter() - started
    _, peak_allocations = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    def run(n):
        target = n * 997 % args.turns
        selected = select_context(index, f"álgebra parâmetro termo{target}", "bench")
        if not selected.ranked_ids or selected.ranked_ids[0] != str(target):
            raise RuntimeError("Benchmark retrieval invariant failed")

    for n in range(min(args.queries, 10)):
        run(n)
    durations = []
    for n in range(args.queries):
        started = perf_counter()
        run(n)
        durations.append((perf_counter() - started) * 1000)
    p95 = sorted(durations)[(95 * len(durations) - 1) // 100]
    print(json.dumps({
        "workload": "generated_retrieval_cost_only",
        "python": platform.python_version(),
        "platform": platform.platform(),
        "turns": args.turns,
        "queries": args.queries,
        "build_seconds_with_tracemalloc": build_seconds,
        "peak_python_allocations_bytes_during_build": peak_allocations,
        "query_median_ms": median(durations),
        "query_p95_ms": p95,
    }, indent=2))


if __name__ == "__main__":
    main()
