import copy
import json
from pathlib import Path

import pytest

from corpus.build import adapt, audit, build, near_duplicates, validate, write_review
from dok_lab.contextual_data import contextual_case, gold_case


GENERATED = Path(__file__).resolve().parents[1] / "corpus" / "generated"


def test_release_corpus_is_reproducible_and_ineligible(tmp_path):
    episodes, materials = build()
    assert validate(episodes, materials) == 136
    assert episodes == json.loads((GENERATED / "episodes.json").read_text())
    assert materials == json.loads((GENERATED / "materials.json").read_text())
    assert all(not gold_case(adapt(row)) and adapt(row)["label"] == "" for row in episodes)
    assert set(row["seed_id"] for row in episodes if row["seed_id"]) == {
        f"{prefix}{i:02d}" for prefix in "BEH" for i in range(1, 8)
    }
    assert not near_duplicates(episodes)
    export = tmp_path / "review.csv"
    write_review(export, episodes, materials)
    assert export.read_bytes() == (GENERATED / "review.csv").read_bytes()


@pytest.mark.parametrize("field, value, message", [
    ("human_validated", True, "Invalid eligibility"),
    ("sufficiency", "insuficiente", "Invalid sufficiency"),
    ("evidence", [{"turn_id": "missing", "quote": "invented"}], "Invalid quoted evidence"),
    ("contrast_group", "B02", "Potential group leakage"),
])
def test_validator_rejects_corruption(field, value, message):
    episodes, materials = build()
    broken = copy.deepcopy(episodes)
    broken[0][field] = value
    with pytest.raises(ValueError, match=message):
        validate(broken, materials)


def test_validator_rejects_forward_reference_and_non_student_evidence():
    episodes, materials = build()
    row = episodes[0]
    row["history"][0]["depends_on"] = [row["current"]["id"]]
    with pytest.raises(ValueError, match="chronology"):
        validate(episodes, materials)
    row["history"][0]["depends_on"] = []
    row["evidence"][0]["turn_id"] = row["history"][0]["id"]
    with pytest.raises(ValueError, match="quoted evidence"):
        validate(episodes, materials)


def test_contrastive_and_mixed_cases_follow_existing_guardrail_policy():
    episodes, _ = build()
    by_id = {row["id"]: row for row in episodes}
    contrasted = [by_id[f"B05-{case}"] for case in ("sem_contexto", "atribuicao", "estrategia")]
    assert len({row["current"]["text"] for row in contrasted}) == 1
    assert [contextual_case(adapt(row))[0].status for row in contrasted] == [
        "abstain", "abstain", "ready"
    ]
    mixed = by_id["B07-mista"]
    assert mixed["candidate_dok"] == 2
    assert contextual_case(adapt(mixed))[0].reason == "delegation_detected"


def test_committed_technical_audit_matches_pipeline():
    episodes, _ = build()
    measured = audit(episodes)
    recorded = json.loads((GENERATED / "technical-audit.json").read_text())
    assert measured["reasons"] == recorded["reasons"]
    for key, value in measured["counts"].items():
        assert value == recorded["counts"][key]
    assert measured["counts"]["admitted_without_candidate_evidence"] == 0
    assert measured["counts"]["non_student_evidence_turns"] == 0
