#!/usr/bin/env python3
"""Treina SetFit usando apenas o split de TREINO; nunca usa o conjunto de teste."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from collections import Counter
from importlib.metadata import version
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from dok_lab.context_guardrail import INPUT_FORMAT
from dok_lab.contextual_data import MANIFEST, gold_case
from dok_lab.bge_adapter import BGEReranker
from dok_lab.retrieval import Retrieval
from dok_lab.prepare_dataset import prepare_dataset
from dok_lab.leakage import corpus_keys
from dok_lab.model_input import model_inputs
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
    parser.add_argument("--retrieval-mode", choices=("lexical", "vector", "hybrid"))
    parser.add_argument("--output-dir", type=Path)
    parser.add_argument("--use-bge-reranker", action="store_true")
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
            not gold_case(r)
            for r in rows
        ):
            print("Treino científico exige human_validated=true e synthetic=false em todas as linhas.", file=sys.stderr)
            return 1
        if any(not r.get("task_family", "").strip() for r in rows):
            print("Treino científico exige task_family em todas as linhas.", file=sys.stderr)
            return 1
        if any(str(r.get("classification_status", "")) != "classifiable" for r in rows):
            print("Dataset contém casos não classificáveis.", file=sys.stderr)
            return 1
    else:
        print("ATENÇÃO: SMOKE TEST, checkpoint NÃO validado cientificamente.", file=sys.stderr)

    label2id = {name: index for index, name in enumerate(labels)}
    id2label = {str(index): name for name, index in label2id.items()}
    train_cfg = config.get("train", {})
    threads = train_cfg.get("cpu_threads", 2)
    os.environ.setdefault("OMP_NUM_THREADS", str(threads))
    os.environ.setdefault("MKL_NUM_THREADS", str(threads))
    reranker = BGEReranker() if args.use_bge_reranker else None
    contextual = not args.smoke_test or any(row.get("history_json") for row in rows)
    options = config.get("retrieval", {}).copy()
    if args.retrieval_mode:
        options["mode"] = args.retrieval_mode
    settings = Retrieval(**options)
    try:
        texts = [text for _, text in prepare_dataset(rows, settings, bool(reranker))] if contextual else [
            row["text"] for row in rows
        ]
        if any(text is None for text in texts):
            raise ValueError("Há casos de treino bloqueados pelo guardrail; revise as anotações.")
    except (KeyError, TypeError, ValueError, RuntimeError) as exc:
        parser.error(str(exc))
    import torch
    from datasets import Dataset
    from setfit import SetFitModel, Trainer, TrainingArguments
    from transformers import set_seed

    torch.set_num_threads(threads)
    dataset = Dataset.from_list([
        {"text": text, "label": label2id[row["label"]]} for row, text in zip(rows, texts)
    ])
    output_dir = args.output_dir or ROOT / config["paths"]["output_dir"]
    if output_dir.exists() and (not output_dir.is_dir() or any(output_dir.iterdir())):
        parser.error("Use um diretório de saída novo ou vazio.")

    set_seed(train_cfg.get("seed", 42))
    model = SetFitModel.from_pretrained(
        config["base_model"],
        revision=config.get("base_model_revision"),
        device="cpu",
        use_differentiable_head=True,
        head_params={"out_features": len(labels)},
    )
    if train_cfg.get("freeze_embeddings", True):
        # The multilingual vocabulary matrix dominates AdamW memory on CPU.
        model.model_body[0].auto_model.get_input_embeddings().requires_grad_(False)
    model.model_body.max_seq_length = train_cfg.get("max_seq_length", 256)
    if contextual and model_inputs(model, list(enumerate(texts)))[1]:
        parser.error("Caso contextual excede max_seq_length; ajuste o limite ou revise os dados.")
    training_args = TrainingArguments(
        output_dir=str(output_dir),
        save_strategy="no",
        report_to="none",
        max_length=model.model_body.max_seq_length,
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
        "input_format": INPUT_FORMAT if contextual else "isolated-smoke",
        "retrieval": asdict(settings),
        "reranker": getattr(reranker, "model_name", None),
        "reranker_revision": getattr(reranker, "revision", None),
        "base_model_revision": config.get("base_model_revision"),
        "dependencies": {package: version(package) for package in (
            "setfit", "torch", "datasets", "transformers", "sentence-transformers"
        )},
        "train_corpus_keys": sorted(corpus_keys(rows)) if contextual and not args.smoke_test else [],
        "train_thread_ids": sorted({row["thread_id"] for row in rows}) if contextual else [],
        "trained_at": datetime.now(timezone.utc).isoformat(),
        "base_model": config["base_model"],
        "num_samples": len(rows),
        "class_counts": dict(counts),
        "labels": labels,
        "label2id": label2id,
        "id2label": id2label,
        "train_config": {"freeze_embeddings": True, **train_cfg},
        "train_csv": str(train_csv.resolve()),
        "train_csv_sha256": hashlib.sha256(train_csv.read_bytes()).hexdigest(),
        "train_text_sha256": sorted({_hash_text(r["text"]) for r in rows}),
        "train_task_families": sorted({r.get("task_family", "").strip() for r in rows if r.get("task_family")}),
        "evaluation_eligible": not args.smoke_test,
        "methodology": "experimental_demonstrated_reasoning_webb_inspired",
        "notes": "Checkpoint experimental; integração requer benchmark independente.",
    }
    (output_dir / MANIFEST).write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(f"Modelo salvo em {output_dir}. evaluation_eligible={not args.smoke_test}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
