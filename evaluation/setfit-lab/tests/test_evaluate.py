"""Check held-out dataset eligibility without generating research metrics."""
from pathlib import Path

import pytest

from dok_lab.context_guardrail import INPUT_FORMAT
from scripts.evaluate import validate


def test_evaluation_checks_eligibility_and_conversation_overlap(tmp_path: Path):
    report_input = tmp_path / "test.csv"
    report_input.write_text("fixture", encoding="utf-8")
    labels = ["dok1", "dok2", "dok3", "dok4"]
    rows = [
        {
            "label": label, "text": f"Caso da classe {label}", "task_family": label,
            "thread_id": f"test-{label}", "classification_status": "classifiable",
            "human_validated": "true", "synthetic": "false",
        }
        for label in labels
    ]
    rows.append({
        **rows[0], "text": "Pedido incompleto", "classification_status": "abstain", "label": "",
    })
    manifest = {
        "evaluation_eligible": True, "input_format": INPUT_FORMAT, "labels": labels,
        "train_csv_sha256": "other", "train_text_sha256": [], "train_task_families": [],
        "train_thread_ids": ["train"], "train_corpus_keys": [],
    }
    validate(rows, manifest, report_input)
    with pytest.raises(ValueError, match="train_thread_ids"):
        validate(rows, {**manifest, "train_thread_ids": [rows[0]["thread_id"]]}, report_input)
    rows[-1]["synthetic"] = "true"
    with pytest.raises(ValueError, match="synthetic=false"):
        validate(rows, manifest, report_input)
