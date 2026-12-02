#!/usr/bin/env python3
"""Treina classificador SetFit 4-way (Webb DOK) com encoder multilíngue."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import yaml
from datasets import Dataset
from setfit import SetFitModel, Trainer, TrainingArguments

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from dok_lab.data import read_train_csv  # noqa: E402


def load_config(path: Path) -> dict:
    with path.open(encoding="utf-8") as handle:
        return yaml.safe_load(handle)


def main() -> int:
    parser = argparse.ArgumentParser(description="Treino SetFit DOK")
    parser.add_argument(
        "--config",
        type=Path,
        default=ROOT / "config" / "default.yaml",
    )
    parser.add_argument(
        "--train-csv",
        type=Path,
        default=None,
        help="Sobrescreve paths.processed_csv do config",
    )
    args = parser.parse_args()

    config = load_config(args.config)
    train_csv = args.train_csv or (ROOT / config["paths"]["processed_csv"])
    if not train_csv.is_file():
        print(f"CSV não encontrado: {train_csv}. Rode scripts/prepare_data.py antes.", file=sys.stderr)
        return 1

    rows = read_train_csv(train_csv)
    if len(rows) < 8:
        print("Menos de 8 exemplos — treino possível, mas métricas não são confiáveis.", file=sys.stderr)

    dataset = Dataset.from_list([{"text": r["text"], "label": r["label"]} for r in rows])
    label_names = config.get("labels") or ["dok1", "dok2", "dok3", "dok4"]
    label2id = {name: index for index, name in enumerate(label_names)}
    id2label = {index: name for name, index in label2id.items()}

    def map_labels(example: dict) -> dict:
        example["label"] = label2id[example["label"]]
        return example

    dataset = dataset.map(map_labels)

    output_dir = ROOT / config["paths"]["output_dir"]
    output_dir.mkdir(parents=True, exist_ok=True)

    model = SetFitModel.from_pretrained(
        config["base_model"],
        labels=list(range(len(label_names))),
        use_differentiable_head=True,
    )
    model.model.card_data.id2label = id2label
    model.model.card_data.label2id = label2id

    train_cfg = config.get("train", {})
    training_args = TrainingArguments(
        batch_size=train_cfg.get("batch_size", 16),
        num_epochs=train_cfg.get("num_epochs", 1),
        max_seq_length=train_cfg.get("max_seq_length", 256),
        seed=train_cfg.get("seed", 42),
    )

    trainer = Trainer(
        model=model,
        args=training_args,
        train_dataset=dataset,
        num_iterations=train_cfg.get("num_iterations", 20),
        column_mapping={"text": "text", "label": "label"},
    )
    trainer.train()
    model.save_pretrained(str(output_dir))

    manifest = {
        "trained_at": datetime.now(timezone.utc).isoformat(),
        "base_model": config["base_model"],
        "num_samples": len(rows),
        "labels": label_names,
        "train_config": train_cfg,
        "train_csv": str(train_csv),
        "methodology": "webb_dok_cognitive_load",
        "notes": "Lab experimental; não substitui dok_service do LumIA até validação/benchmark.",
    }
    (output_dir / "dok_lab_manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    print(f"Modelo salvo em {output_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())