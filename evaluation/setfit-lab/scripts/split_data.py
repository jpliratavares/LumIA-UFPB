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
from dok_lab.data import read_train_csv  # noqa: E402

LABELS = {"dok1", "dok2", "dok3", "dok4"}


def split_rows(rows: list[dict], seed: int = 42) -> dict[str, list[dict]]:
    """Divisão por família; nenhum grupo ou texto pode atravessar conjuntos."""
    eligible = []
    abstentions = []
    thread_families = {}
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
        if thread_families.setdefault(thread, family) != family:
            raise ValueError("Uma conversa deve pertencer a uma única família de split")
        item = dict(row)
        item.update(
            text=text, label=label, task_family=family, thread_id=thread,
            classification_status=status,
        )
        (eligible if status == "classifiable" else abstentions).append(item)

    groups: dict[str, list[dict]] = defaultdict(list)
    normalized_texts: dict[str, str] = {}
    for row in eligible + abstentions:
        family = row["task_family"]
        key = " ".join(row["text"].casefold().split())
        if key in normalized_texts and normalized_texts[key] != family:
            raise ValueError("Texto duplicado em famílias diferentes: " + row["case_id"])
        normalized_texts[key] = family
        if row["classification_status"] == "classifiable":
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
    family_partitions = {
        row["task_family"]: name for name, items in result.items() for row in items
    }
    for row in abstentions:
        family = row["task_family"]
        name = family_partitions.get(family)
        if name is None:
            selector = int.from_bytes(hashlib.sha256(f"{seed}:{family}".encode()).digest()[:4])
            name = "validation" if selector % 2 else "test"
        if name != "train":
            result[name].append(row)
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
