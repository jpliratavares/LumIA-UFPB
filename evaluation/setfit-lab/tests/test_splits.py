"""Testes das regras de elegibilidade e ausência de vazamento nos splits."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

LAB_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = LAB_ROOT / "scripts" / "split_data.py"


def load_split_module():
    import sys

    sys.path.insert(0, str(LAB_ROOT / "src"))
    spec = importlib.util.spec_from_file_location("split_data", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def make_rows():
    return [
        {
            "case_id": f"{label}-{group}",
            "text": f"Tarefa {label} {group}",
            "label": label,
            "task_family": f"{label}-family-{group}",
            "human_validated": "True",
            "synthetic": "False",
            "thread_id": f"{label}-{group}",
            "history_json": "[]",
            "classification_status": "classifiable",
        }
        for label in ("dok1", "dok2", "dok3", "dok4")
        for group in range(6)
    ]


def test_splits_are_disjoint_and_reproducible():
    module = load_split_module()
    result = module.split_rows(make_rows(), seed=42)
    repeat = module.split_rows(make_rows(), seed=42)
    assert result == repeat
    for split in result.values():
        assert {r["label"] for r in split} == {"dok1", "dok2", "dok3", "dok4"}
    families = [{r["task_family"] for r in split} for split in result.values()]
    assert not (families[0] & families[1])
    assert not (families[0] & families[2])
    assert not (families[1] & families[2])


def test_requires_three_independent_families_for_each_class():
    module = load_split_module()
    with pytest.raises(ValueError, match="3 famílias"):
        module.split_rows(make_rows()[:2])


def test_rejects_unvalidated_as_training_gold():
    module = load_split_module()
    rows = make_rows()
    rows[0]["human_validated"] = "False"
    result = module.split_rows(rows)
    assert all(r["case_id"] != rows[0]["case_id"] for split in result.values() for r in split)


def test_rejects_same_text_in_different_families():
    module = load_split_module()
    rows = make_rows()
    rows[1]["text"] = rows[0]["text"]
    with pytest.raises(ValueError, match="duplicado"):
        module.split_rows(rows)


def test_shared_student_and_equivalence_metadata_group_partitions():
    module = load_split_module()
    rows = make_rows()
    rows[0]["student_id"] = rows[6]["student_id"] = "pseudonym-A"
    rows[6]["equivalence_id"] = rows[12]["equivalence_id"] = "rephrasing-A"
    result = module.split_rows(rows)
    expected = {rows[i]["case_id"] for i in (0, 6, 12)}
    assert any(expected <= {row["case_id"] for row in part} for part in result.values())


def test_shared_history_connects_families():
    import json

    module = load_split_module()
    rows = make_rows()
    for i in (0, 6):
        rows[i]["history_json"] = json.dumps([{
            "text": "Primeiro calculei a primeira matriz e depois escrevi a transposta completa.",
        }])
    result = module.split_rows(rows)
    expected = {rows[i]["case_id"] for i in (0, 6)}
    assert any(expected <= {row["case_id"] for row in part} for part in result.values())
