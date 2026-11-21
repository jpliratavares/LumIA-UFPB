"""Offline integration test with a tiny randomly initialized neural encoder."""
import csv
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]


def make_tiny_encoder(tmp_path):
    import torch
    from sentence_transformers import SentenceTransformer, models
    from transformers import BertConfig, BertModel, BertTokenizer, set_seed

    torch.set_num_threads(2)
    set_seed(42)
    encoder = tmp_path / "bert"
    encoder.mkdir()
    (encoder / "vocab.txt").write_text(
        "[PAD]\n[UNK]\n[CLS]\n[SEP]\n[MASK]\ncalculei\nhipotese\nderivada\n"
        "equacao\nprova\nfuncao\nquadratica\n", encoding="utf-8",
    )
    BertTokenizer(str(encoder / "vocab.txt")).save_pretrained(encoder)
    BertModel(BertConfig(vocab_size=13, hidden_size=16, num_hidden_layers=1,
                         num_attention_heads=2, intermediate_size=32)).save_pretrained(encoder)
    transformer = models.Transformer(str(encoder), max_seq_length=96)
    base_model = tmp_path / "base"
    SentenceTransformer(modules=[transformer, models.Pooling(16)]).save(str(base_model))

    return base_model


def test_contextual_training_checkpoint_and_inference(tmp_path):
    pytest.importorskip("setfit")
    supplied = os.environ.get("DOK_LAB_SMOKE_ENCODER")
    base_model = Path(supplied) if supplied else make_tiny_encoder(tmp_path)

    config = tmp_path / "config.json"
    retrieval_mode = os.environ.get("DOK_LAB_SMOKE_MODE", "lexical")
    config.write_text(json.dumps({
        "retrieval": {"mode": retrieval_mode},
        "base_model": str(base_model),
        "labels": ["dok4", "dok3", "dok2", "dok1"],
        "train": {"batch_size": 4, "num_iterations": 1, "max_seq_length": 256, "seed": 42},
    }), encoding="utf-8")
    history = [{
        "id": "s1", "role": "student", "thread_id": "aula",
        "sequence": 1, "text": "Calculei a derivada da função quadrática.",
    }]
    train = tmp_path / "train.csv"
    with train.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["text", "label", "thread_id", "history_json"])
        for label, topic in enumerate(("derivada", "equação", "prova", "função"), 1):
            for number in range(2):
                writer.writerow([
                    f"Calculei {topic} pelo método {number}.", f"dok{label}", "aula",
                    json.dumps(history),
                ])
    model = tmp_path / "checkpoint"
    env = dict(os.environ, HF_HUB_OFFLINE="1", OMP_NUM_THREADS="2", MKL_NUM_THREADS="2")

    def run(script, *args, check=True):
        result = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / script), *map(str, args)],
            env=env, text=True, capture_output=True, timeout=120,
        )
        if check:
            assert result.returncode == 0, result.stdout + result.stderr
        return result

    reranking = ["--use-bge-reranker"] if os.environ.get("DOK_LAB_SMOKE_BGE") == "1" else []
    run("train_setfit.py", "--smoke-test", "--config", config, "--train-csv", train,
        "--output-dir", model, *reranking)
    manifest = json.loads((model / "dok_lab_manifest.json").read_text())
    assert manifest["id2label"]["0"] == "dok4"
    assert manifest["evaluation_eligible"] is False

    history_path = tmp_path / "history.json"
    history_path.write_text(json.dumps(history), encoding="utf-8")
    args = ["--history-json", history_path, "--thread-id", "aula", "--model-dir", model, *reranking]
    ready = json.loads(run("predict_contextual.py", *args, "--text", "Por que isso acontece?").stdout)
    assert ready["status"] == "ready"
    assert ready["student_evidence_ids"] == ["s1"]
    assert ready["dok"] in manifest["labels"]
    abstain = json.loads(run("predict_contextual.py", *args, "--text", "Planeje toda a pesquisa.").stdout)
    assert abstain["status"] == "abstain" and abstain["dok"] is None
    report = tmp_path / "report.json"
    rejected = run("evaluate.py", "--model-dir", model, "--test-csv", train,
                   "--report", report, check=False)
    assert rejected.returncode != 0 and "checkpoint contextual elegível" in rejected.stderr
    assert not report.exists()
