#!/usr/bin/env python3
"""Cria splits independentes e agrupados a partir de anotações revisadas."""

from __future__ import annotations

import argparse
import csv
import hashlib
import random
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from dok_lab.contextual_data import gold_case
from dok_lab.leakage import fingerprints, require_independent
from dok_lab.data import read_train_csv  # noqa: E402

LABELS = {"dok1", "dok2", "dok3", "dok4"}


def split_rows(rows: list[dict], seed: int = 42) -> dict[str, list[dict]]:
    """Divisão por família; nenhum grupo ou texto pode atravessar conjuntos."""
    eligible = []
    abstentions = []
    for row in rows:
        if not gold_case(row):
            continue
        status = row.get("classification_status", "").strip()
        if status not in {"classifiable", "abstain"}:
            raise ValueError("Use classification_status=classifiable ou abstain")
        label = row.get("label", "").strip().lower()
        text = row.get("text", "").strip()
        if not text or (label not in LABELS if status == "classifiable" else bool(label)):
            raise ValueError(f"Exemplo validado inválido: {row.get('case_id', '<sem ID>')}")
        family = row.get("task_family", "").strip()
        thread = row.get("thread_id", "").strip()
        if not family or not thread or not row.get("history_json"):
            raise ValueError("Informe task_family, thread_id e history_json")
        item = dict(row)
        item.update(
            text=text, label=label, task_family=family, thread_id=thread,
            classification_status=status,
        )
        (eligible if status == "classifiable" else abstentions).append(item)

    # Join conversations, students, equivalent reformulations and shared contexts
    # before attempting any label stratification.
    parents = {}

    def root(family):
        parents.setdefault(family, family)
        while parents[family] != family:
            parents[family] = parents[parents[family]]
            family = parents[family]
        return family

    owner = {}
    for row in eligible + abstentions:
        family = row["task_family"]
        for key in fingerprints(row):
            previous = owner.setdefault(key, family)
            if key[0] == "text" and previous != family:
                raise ValueError("Texto duplicado em famílias diferentes: " + row["case_id"])
            parents[root(family)] = root(previous)

    groups = defaultdict(list)
    for row in eligible + abstentions:
        groups[root(row["task_family"])].append(row)

    labels_by_group = {
        group: {row["label"] for row in items if row["label"]}
        for group, items in groups.items()
    }
    totals = Counter(label for labels in labels_by_group.values() for label in labels)
    for label in sorted(LABELS):
        if totals[label] < 3:
            raise ValueError(f"{label}: são necessárias ao menos 3 famílias/grupos independentes")

    rng = random.Random(seed)
    names = ("train", "validation", "test")
    labeled = sorted(group for group, labels in labels_by_group.items() if labels)
    best = None
    best_cost = float("inf")
    for _ in range(64):
        order = rng.sample(labeled, len(labeled))
        counts = {name: Counter() for name in names}
        assignment = {}
        for group in order:
            labels = labels_by_group[group]
            def cost(name):
                target = 0.6 if name == "train" else 0.2
                return sum(
                    (counts[name][label] + 0.5) / totals[label] - target
                    - (1.0 if not counts[name][label] else 0.0)
                    for label in sorted(labels)
                )
            name = min(rng.sample(names, len(names)), key=cost)
            counts[name].update(labels)
            assignment[group] = name
        if all(set(counts[name]) == LABELS for name in names):
            distance = sum(
                abs(counts[name][label] / totals[label] - (0.6 if name == "train" else 0.2))
                for name in names for label in sorted(LABELS)
            )
            if distance < best_cost:
                best, best_cost = assignment, distance
    if best is None:
        raise ValueError("Não foi possível estratificar os grupos independentes nas três partições")

    result = {name: [] for name in names}
    for group, items in groups.items():
        name = best.get(group)
        if name is None:
            selector = hashlib.sha256(f"{seed}:{group}".encode()).digest()[0]
            name = "validation" if selector % 2 else "test"
        result[name].extend(
            row for row in items if name != "train" or row["classification_status"] == "classifiable"
        )
    require_independent(result)
    return result


def write_csv(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fields = list(dict.fromkeys(key for row in rows for key in row.keys()))
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def main() -> int:
    parser = argparse.ArgumentParser(description="Split DOK por famílias de tarefas.")
    parser.add_argument("--input", type=Path, default=ROOT / "data/raw/annotated.csv")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "data/processed")
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    if not args.input.is_file():
        parser.error(f"Anotações não encontradas: {args.input}")
    try:
        splits = split_rows(read_train_csv(args.input), seed=args.seed)
    except ValueError as exc:
        print(f"Dataset não elegível: {exc}", file=sys.stderr)
        return 1

    if any((args.output_dir / f"{name}.csv").exists() for name in splits):
        parser.error("Use um diretório novo para preservar as partições existentes.")
    for name, rows in splits.items():
        write_csv(args.output_dir / f"{name}.csv", rows)
        print(f"{name}: {len(rows)} exemplos; {dict(Counter(r['label'] for r in rows))}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
