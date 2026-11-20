#!/usr/bin/env python3
"""Cria splits independentes e agrupados a partir de anotações revisadas."""

from __future__ import annotations

import argparse
import csv
import random
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from dok_lab.data import read_train_csv  # noqa: E402

LABELS = {"dok1", "dok2", "dok3", "dok4"}


def split_rows(rows: list[dict], seed: int = 42) -> dict[str, list[dict]]:
    """Divisão por família; nenhum grupo ou texto pode atravessar conjuntos."""
    eligible = []
    for row in rows:
        if str(row.get("human_validated", "")).strip().lower() not in {"true", "1", "yes"}:
            continue
        if str(row.get("classification_status", "classifiable")).strip() != "classifiable":
            continue
        label = row.get("label", "").strip().lower()
        text = row.get("text", "").strip()
        if label not in LABELS or not text:
            raise ValueError(f"Exemplo validado inválido: {row.get('case_id', '<sem ID>')}")
        family = row.get("task_family", "").strip()
        if not family:
            raise ValueError(f"task_family ausente: {row.get('case_id', '<sem ID>')}")
        item = dict(row)
        item.update(text=text, label=label, task_family=family)
        eligible.append(item)

    groups: dict[str, list[dict]] = defaultdict(list)
    normalized_texts: dict[str, str] = {}
    for row in eligible:
        family = row["task_family"]
        key = " ".join(row["text"].casefold().split())
        if key in normalized_texts and normalized_texts[key] != family:
            raise ValueError("Texto duplicado em famílias diferentes: " + row["case_id"])
        normalized_texts[key] = family
        groups[family].append(row)

    by_label: dict[str, list[str]] = defaultdict(list)
    for family, items in groups.items():
        labels = {item["label"] for item in items}
        if len(labels) != 1:
            raise ValueError(f"Família {family!r} contém vários níveis DOK; revise o agrupamento.")
        by_label[next(iter(labels))].append(family)

    for label in sorted(LABELS):
        if len(by_label[label]) < 3:
            raise ValueError(
                f"{label}: são necessárias ao menos 3 famílias revisadas "
                f"(encontradas {len(by_label[label])}). Não é possível gerar "
                "treino, validação e teste independentes."
            )

    result: dict[str, list[dict]] = {"train": [], "validation": [], "test": []}
    rng = random.Random(seed)
    for label in sorted(LABELS):
        families = sorted(by_label[label])
        rng.shuffle(families)
        n = len(families)
        n_test = max(1, round(n * 0.20))
        n_val = max(1, round(n * 0.20))
        if n - n_test - n_val < 1:
            raise ValueError(f"{label}: famílias insuficientes para o split.")
        assignments = (
            [("test", f) for f in families[:n_test]]
            + [("validation", f) for f in families[n_test : n_test + n_val]]
            + [("train", f) for f in families[n_test + n_val :]]
        )
        for partition, family in assignments:
            result[partition].extend(groups[family])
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

    for name, rows in splits.items():
        write_csv(args.output_dir / f"{name}.csv", rows)
        print(f"{name}: {len(rows)} exemplos; {dict(Counter(r['label'] for r in rows))}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
