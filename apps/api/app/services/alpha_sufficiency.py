"""Opt-in task coverage experiment. No production imports or automatic live calls."""
import argparse
import asyncio
import json
from pathlib import Path

from pydantic import Field

from .dok_evidence_experiment import (
    EXTRACTION_PROMPT, Criterion, Decision, EvidenceExtraction, ExperimentCase,
    Source, StrictModel, ValidatedReview, decide, validate_case, validate_evidence,
)

EXTRA = "alpha_contextual"
CONTEXTUAL = Criterion(
    id=EXTRA,
    description="Existe requisito indispensável fora dos três critérios gerais? "
                "Identifique a operação e justifique a lacuna. Para contradicted, "
                "explique como os requisitos estão cobertos. Na dúvida use insufficient.",
)
GENERAL_PROMPT = EXTRACTION_PROMPT + (
    " Considere a solução mínima admissível, sem presumir intenção docente. "
    "Não classifique Bloom. sufficient é booleano: os critérios gerais e suas "
    "evidências cobrem todas as exigências da tarefa sem ambiguidade? "
    "Preencher todos os critérios não garante cobertura. Em reason explique "
    "a cobertura ou a lacuna. Não exija uma operação opcional."
)
SPECIFIC_PROMPT = EXTRACTION_PROMPT + (
    " Reavalie apenas os critérios em criteria, incluindo alpha_contextual. "
    "general_criteria e initial são contexto para detectar lacunas. "
    "Retorne sufficient=true apenas se a cobertura após esta investigação "
    "estiver fundamentada e sem ambiguidade. Explique em reason. Não classifique Bloom."
)


class Assessment(EvidenceExtraction):
    sufficient: bool
    reason: str = Field(min_length=1, max_length=600)


class Result(StrictModel):
    rubric_version: str
    initial: list[ValidatedReview]
    declared: bool
    reason: str
    initial_pass: bool
    specific: list[ValidatedReview]
    specific_declared: bool | None
    specific_reason: str | None
    consolidated: list[ValidatedReview]
    outcome: str
    decision: Decision | None


async def run(case: ExperimentCase, *, structured=None) -> Result:
    validate_case(case)
    if (case.target != "task" or not any(s.kind == "task" for s in case.sources)
            or len(case.criteria) != 3 or any(c.id == EXTRA for c in case.criteria)):
        raise ValueError("Expected task sources and three distinct general criteria")
    if structured is None:
        from .dev_lab_service import _structured
        structured = _structured

    data = {"target": case.target, "sources": [s.model_dump() for s in case.sources],
            "criteria": [c.model_dump() for c in case.criteria]}
    first = await structured(GENERAL_PROMPT, data, Assessment)
    initial = validate_evidence(case, first)
    missing = {v.review.criterion_id for v in initial if v.effective_status == "insufficient"}
    passed = first.sufficient and not missing
    second = None
    specific = []
    merged = initial
    outcome = "general"
    if not passed:
        # Preserve verified judgments. Only unresolved criteria can be repaired.
        retry = [c for c in case.criteria if c.id in missing] + [CONTEXTUAL]
        supplement = case.model_copy(update={"criteria": retry, "rules": []})
        payload = {**data, "general_criteria": data["criteria"],
                   "initial": [v.model_dump() for v in initial],
                   "initial_reason": first.reason,
                   "criteria": [c.model_dump() for c in retry]}
        second = await structured(SPECIFIC_PROMPT, payload, Assessment)
        specific = validate_evidence(supplement, second)
        by_id = {v.review.criterion_id: v for v in specific}
        merged = [by_id.get(v.review.criterion_id, v) for v in initial]
        if any(v.effective_status == "insufficient" for v in specific) or not second.sufficient:
            outcome = "insufficient"
        elif by_id[EXTRA].effective_status == "supported":
            # Existing general rules do not encode the newly identified demand.
            outcome = "unmapped_requirement"
        else:
            outcome = "recovered"

    return Result(
        rubric_version=case.rubric_version, initial=initial, declared=first.sufficient,
        reason=first.reason, initial_pass=passed, specific=specific,
        specific_declared=second.sufficient if second else None,
        specific_reason=second.reason if second else None, consolidated=merged,
        outcome=outcome, decision=decide(case, merged) if outcome in ("general", "recovered") else None,
    )


class Sample(StrictModel):
    id: str = Field(min_length=1)
    task: str = Field(min_length=1)
    expected_sufficient: bool


class Pilot(StrictModel):
    rubric_version: str
    criteria: list[Criterion] = Field(min_length=3, max_length=3)
    cases: list[Sample] = Field(min_length=1)

    def make_case(self, sample):
        return ExperimentCase(rubric_version=self.rubric_version, target="task",
                              criteria=self.criteria, sources=[Source(id="q", kind="task", text=sample.task)])


def metrics(pairs):
    """Pairs are (reference sufficient, predicted sufficient)."""
    counts = dict(tp=0, fp=0, tn=0, fn=0)
    for expected, predicted in pairs:
        counts[("t" if expected == predicted else "f") + ("p" if predicted else "n")] += 1
    positives = counts["tp"] + counts["fp"]
    negatives = counts["tn"] + counts["fp"]
    return {**counts, "precision": counts["tp"] / positives if positives else None,
            "fpr": counts["fp"] / negatives if negatives else None}


async def benchmark(pilot, *, structured=None):
    results = {}
    if len({s.id for s in pilot.cases}) != len(pilot.cases):
        raise ValueError("Repeated sample ID")
    for sample in pilot.cases:
        results[sample.id] = await run(pilot.make_case(sample), structured=structured)
    return {
        "results": {key: value.model_dump() for key, value in results.items()},
        "metrics": {field: metrics((s.expected_sufficient, getattr(results[s.id], field))
                                   for s in pilot.cases) for field in ("declared", "initial_pass")},
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pilot", type=Path)
    parser.add_argument("--live", action="store_true", required=True)
    args = parser.parse_args()
    from . import llm_service
    if not llm_service.GROQ_API_KEY:
        parser.error("Configure GROQ_API_KEY for live experiments")
    pilot = Pilot.model_validate_json(args.pilot.read_text(encoding="utf8"))
    report = asyncio.run(benchmark(pilot))
    print(json.dumps({"model": llm_service.GROQ_MODEL, **report}, indent=2, ensure_ascii=False))
