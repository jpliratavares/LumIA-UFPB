#!/usr/bin/env python3
"""Treina SetFit usando apenas o split de TREINO; nunca usa o conjunto de teste."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections import Counter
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


def _hash_text(text: str) -> str:
    normalized = " ".join(text.casefold().split())
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser(description="Treino SetFit DOK")
    parser.add_argument("--config", type=Path, default=ROOT / "config/default.yaml")
    parser.add_argument("--train-csv", type=Path, default=None)
    parser.add_argument(
        "--smoke-test", action="store_true",
        help="Permite seeds não validados para testar a execução, nunca como evidência científica.",
    )
    args = parser.parse_args()

    config = load_config(args.config)
    train_csv = args.train_csv or (ROOT / config["paths"]["processed_csv"])
    if not train_csv.is_file():
        print(f"Treino não encontrado: {train_csv}. Rode scripts/split_data.py.", file=sys.stderr)
        return 1

    rows = read_train_csv(train_csv)
    labels = config.get("labels") or ["dok1", "dok2", "dok3", "dok4"]
    if len(labels) != 4 or set(labels) != {"dok1", "dok2", "dok3", "dok4"}:
        print("Configuração deve conter exatamente os quatro níveis Webb DOK.", file=sys.stderr)
        return 1
    if not rows:
        print("CSV de treino vazio.", file=sys.stderr)
        return 1
    if any(not r.get("text", "").strip() or r.get("label") not in labels for r in rows):
        print("CSV contém texto vazio ou rótulos desconhecidos.", file=sys.stderr)
        return 1
    counts = Counter(row["label"] for row in rows)
    if set(counts) != set(labels):
        print("Treino precisa conter exemplos das quatro classes DOK.", file=sys.stderr)
        return 1
    if not args.smoke_test:
        if any(
            str(r.get("human_validated", "")).strip().lower() not in {"true", "1", "yes"}
            for r in rows
        ):
            print("Treino científico exige human_validated=true em todas as linhas.", file=sys.stderr)
            return 1
        if any(not r.get("task_family", "").strip() for r in rows):
            print("Treino científico exige task_family em todas as linhas.", file=sys.stderr)
            return 1
        if any(str(r.get("classification_status", "classifiable")) != "classifiable" for r in rows):
            print("Dataset contém casos não classificáveis.", file=sys.stderr)
            return 1
    else:
        print("ATENÇÃO: SMOKE TEST, checkpoint NÃO validado cientificamente.", file=sys.stderr)

    label2id = {name: index for index, name in enumerate(labels)}
    id2label = {str(index): name for name, index in label2id.items()}
    dataset = Dataset.from_list([
        {"text": row["text"], "label": label2id[row["label"]]} for row in rows
    ])
    output_dir = ROOT / config["paths"]["output_dir"]
    output_dir.mkdir(parents=True, exist_ok=True)

    model = SetFitModel.from_pretrained(
        config["base_model"],
        labels=list(range(len(labels))),
        use_differentiable_head=True,
        head_params={"out_features": len(labels)},
    )
    # The differentiable classification head must expose one output per DOK label.
    # Label mappings are recorded in the experiment manifest below.
    # SetFitModel has no nested `.model` attribute in the installed SetFit API.
    train_cfg = config.get("train", {})
    training_args = TrainingArguments(
        batch_size=train_cfg.get("batch_size", 16),
        num_epochs=train_cfg.get("num_epochs", 1),
        num_iterations=train_cfg.get("num_iterations", 20),
        seed=train_cfg.get("seed", 42),
    )
    trainer = Trainer(
        model=model,
        args=training_args,
        train_dataset=dataset,
        column_mapping={"text": "text", "label": "label"},
    )
    trainer.train()
    model.save_pretrained(str(output_dir))

    manifest = {
        "trained_at": datetime.now(timezone.utc).isoformat(),
        "base_model": config["base_model"],
        "num_samples": len(rows),
        "class_counts": dict(counts),
        "labels": labels,
        "label2id": label2id,
        "id2label": id2label,
        "train_config": train_cfg,
        "train_csv": str(train_csv.resolve()),
        "train_csv_sha256": hashlib.sha256(train_csv.read_bytes()).hexdigest(),
        "train_text_sha256": sorted({_hash_text(r["text"]) for r in rows}),
        "train_task_families": sorted({r.get("task_family", "").strip() for r in rows if r.get("task_family")}),
        "evaluation_eligible": not args.smoke_test,
        "methodology": "webb_dok_cognitive_demand",
        "notes": "Checkpoint experimental; integração requer benchmark independente.",
    }
    (output_dir / "dok_lab_manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(f"Modelo salvo em {output_dir}. evaluation_eligible={not args.smoke_test}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
