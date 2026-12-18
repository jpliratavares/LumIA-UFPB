"""Data-driven lab reviewer evaluation, without retrieval, generation or session writes."""
from __future__ import annotations

import argparse
import asyncio
import hashlib
import inspect
import json
from pathlib import Path
from typing import Literal

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.services import dev_lab_service as lab

DATASETS = Path(__file__).resolve().parent / "benchmarks" / "pedagogical_scope"


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Source(Record):
    source: str = Field(min_length=1)
    text: str = Field(min_length=1, max_length=2000)


class Expected(Record):
    semantic_relevance: bool
    documentary_support: bool
    pedagogical_scope: bool
    rationale: str = Field(min_length=1)

    @property
    def approved(self):
        return self.semantic_relevance and self.documentary_support and self.pedagogical_scope


class LabelledCandidate(Record):
    candidate_id: str = Field(pattern=r"^[a-z0-9_]+$")
    input: lab.Candidate
    expected: Expected


class Case(Record):
    case_id: str = Field(pattern=r"^[a-z0-9_]+$")
    subject: str = Field(min_length=1)
    objective: str = Field(min_length=1, max_length=500)
    contrast_group: str | None = None
    tags: list[str]
    sources: list[Source] = Field(min_length=1, max_length=6)
    expected_objective_supported: bool
    candidates: list[LabelledCandidate] = Field(min_length=1, max_length=5)

    @model_validator(mode="after")
    def check_candidates(self):
        ids = [c.candidate_id for c in self.candidates]
        texts = [c.input.question for c in self.candidates]
        if len(set(ids)) != len(ids) or len(set(texts)) != len(texts):
            raise ValueError("Candidate IDs and question text must be unique within each case.")
        for c in self.candidates:
            if c.input.source_index > len(self.sources):
                raise ValueError(f"Invalid source index for {c.candidate_id}.")
            if not lab._literal_quote(c.input.grounding_quote, self.sources[c.input.source_index - 1].text):
                raise ValueError(f"Each fixture quote must appear literally in its cited source: {c.candidate_id}.")
        if not self.expected_objective_supported and any(c.expected.approved for c in self.candidates):
            raise ValueError("Unsupported objectives cannot contain fully supported, in-scope candidates.")
        return self

    @property
    def expected_ids(self):
        return [c.candidate_id for c in self.candidates
                if self.expected_objective_supported and c.expected.approved]

    @property
    def expected_outcome(self):
        if self.expected_ids:
            return "offered"
        return "objective_unverified" if self.expected_objective_supported else "objective_unsupported"


class Dataset(Record):
    dataset_id: str
    version: str
    split: Literal["regression", "pilot"]
    label_status: Literal["developer_agreed_regression", "provisional_ai", "human_validated"]
    synthetic: bool
    cases: list[Case] = Field(min_length=1)

    @model_validator(mode="after")
    def check_cases(self):
        if len({c.case_id for c in self.cases}) != len(self.cases):
            raise ValueError("Duplicate case_id.")
        groups = {c.contrast_group for c in self.cases if c.contrast_group}
        for group in groups:
            cases = [c for c in self.cases if c.contrast_group == group]
            if len(cases) != 2 or cases[0].objective == cases[1].objective:
                raise ValueError(f"Contrast group {group!r} requires exactly two distinct objectives.")
            first, second = cases
            if first.subject != second.subject or first.sources != second.sources:
                raise ValueError(f"Contrast group {group!r} must preserve subject and documentary evidence.")
            # Equality includes count, order, IDs and the full candidate payload
            # (including its generator-assigned objective). Only the top-level
            # learning objective may vary in the request to the reviewer.
            if [(c.candidate_id, c.input.model_dump()) for c in first.candidates] != [
                (c.candidate_id, c.input.model_dump()) for c in second.candidates
            ]:
                raise ValueError(f"Contrast group {group!r} must preserve the complete ordered candidate set.")
            if not first.expected_objective_supported or not second.expected_objective_supported:
                raise ValueError(f"Contrast group {group!r} must have documentary coverage of both objectives.")
            for a, b in zip(first.candidates, second.candidates):
                if (a.expected.semantic_relevance, a.expected.documentary_support) != (
                    b.expected.semantic_relevance, b.expected.documentary_support
                ):
                    raise ValueError(f"Contrast group {group!r} may vary only the expected pedagogical-scope criterion.")
            if first.expected_ids == second.expected_ids:
                raise ValueError(f"Contrast group {group!r} must flip at least one expected decision.")
        return self


def load_dataset(path: Path) -> Dataset:
    return Dataset.model_validate_json(path.read_text(encoding="utf-8"), strict=True)


async def close_test_client():
    """Release the process-local Groq client before its test event loop closes."""
    client = lab.llm_service._groq_client
    if client is not None:
        lab.llm_service._groq_client = None
        outcome = client.close()
        if inspect.isawaitable(outcome):
            await outcome


async def evaluate_case(case: Case, repetition: int = 1) -> dict:
    # Only the original request fields reach the real reviewer. Expected
    # decisions, rationale, case IDs and tags stay outside the model input.
    observed_ids = None
    error = None
    try:
        offered = await lab._review_objective_questions(
            case.subject, case.objective, [s.model_dump() for s in case.sources],
            [c.input.model_copy(deep=True) for c in case.candidates],
        )
        ids_by_question = {c.input.question: c.candidate_id for c in case.candidates}
        observed_ids = [ids_by_question[q.question] for q in offered]
        observed_outcome = "offered"
    except HTTPException as exc:
        code = exc.detail.get("code") if isinstance(exc.detail, dict) else None
        if exc.status_code == 422 and code in {"objective_unsupported", "objective_unverified"}:
            observed_outcome = code
            observed_ids = []
        else:
            observed_outcome = "technical_error"
            error = {"type": type(exc).__name__, "http_status": exc.status_code}
    except Exception as exc:
        observed_outcome = "technical_error"
        error = {"type": type(exc).__name__}
    return {
        "case_id": case.case_id, "subject": case.subject, "tags": case.tags,
        "contrast_group": case.contrast_group, "repetition": repetition,
        "expected_outcome": case.expected_outcome, "observed_outcome": observed_outcome,
        "expected_ids": case.expected_ids, "observed_ids": observed_ids,
        "matched": observed_outcome == case.expected_outcome and observed_ids == case.expected_ids,
        "technical_error": error,
        "decisions": [
            {"candidate_id": c.candidate_id,
             "expected_dimensions": c.expected.model_dump(exclude={"rationale"}),
             "expected_approved": c.candidate_id in case.expected_ids,
             "observed_approved": None if observed_ids is None else c.candidate_id in observed_ids}
            for c in case.candidates
        ],
    }


def summarize(results: list[dict]) -> dict:
    tp = tn = fp = fn = unresolved = scope_negatives = scope_false_accepts = 0
    for result in results:
        for d in result["decisions"]:
            expected, observed = d["expected_approved"], d["observed_approved"]
            if observed is None:
                unresolved += 1
                continue
            if expected:
                tp += observed
                fn += not observed
            else:
                fp += observed
                tn += not observed
            dimensions = d["expected_dimensions"]
            if not expected and dimensions["semantic_relevance"] and dimensions["documentary_support"] and not dimensions["pedagogical_scope"]:
                scope_negatives += 1
                scope_false_accepts += observed
    def ratio(num, den):
        return round(num / den, 4) if den else None
    group_runs = {}
    for row in results:
        if row["contrast_group"]:
            group_runs.setdefault((row["contrast_group"], row["repetition"]), []).append(row["matched"])
    return {
        "case_runs": len(results), "exact_case_matches": sum(r["matched"] for r in results),
        "technical_error_cases": sum(r["technical_error"] is not None for r in results),
        "correct_abstentions": sum(r["matched"] and r["expected_outcome"] != "offered" for r in results),
        "contrast_group_runs": len(group_runs), "contrast_group_matches": sum(all(v) for v in group_runs.values()),
        "confusion_matrix": {"tp": tp, "tn": tn, "fp": fp, "fn": fn, "unresolved": unresolved},
        "decision_accuracy_on_resolved": ratio(tp + tn, tp + tn + fp + fn),
        "precision_on_resolved": ratio(tp, tp + fp), "recall_on_resolved": ratio(tp, tp + fn),
        "scope_only_negative_decisions_resolved": scope_negatives,
        "scope_only_false_accepts": scope_false_accepts,
        "scope_only_false_accept_rate_on_resolved": ratio(scope_false_accepts, scope_negatives),
    }


async def run_dataset(dataset: Dataset, repetitions: int, delay: float) -> list[dict]:
    results = []
    try:
        for repetition in range(1, repetitions + 1):
            for case in dataset.cases:
                if results and delay:
                    await asyncio.sleep(delay)
                result = await evaluate_case(case, repetition)
                results.append(result)
                status = "PASS" if result["matched"] else "ERROR" if result["technical_error"] else "FAIL"
                print(f"[{repetition}] {case.case_id}: {status}", flush=True)
    finally:
        await close_test_client()
    return results


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", choices=["regression", "pilot"], default="pilot")
    parser.add_argument("--dataset", type=Path, help="Alternative versioned fixture JSON")
    parser.add_argument("--validate-only", action="store_true", help="Validate offline without inference")
    parser.add_argument("--allow-provisional", action="store_true", help="Opt into an exploratory AI-labelled pilot")
    parser.add_argument("--repetitions", type=int, default=1)
    parser.add_argument("--delay", type=float, default=2.0, help="Seconds between case requests")
    parser.add_argument("--output", type=Path, help="Optional JSON report path")
    args = parser.parse_args()
    if not 1 <= args.repetitions <= 20 or not 0 <= args.delay <= 120:
        parser.error("repetitions must be 1–20 and delay 0–120 seconds")
    path = args.dataset or DATASETS / f"{args.split}.json"
    dataset = load_dataset(path)
    metadata = {
        "dataset_id": dataset.dataset_id, "version": dataset.version, "split": dataset.split,
        "label_status": dataset.label_status, "dataset_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "protocol": lab.PROTOCOL, "model": lab.llm_service.GROQ_MODEL,
        "cases": len(dataset.cases), "subjects": len({c.subject for c in dataset.cases}),
        "candidate_decisions": sum(len(c.candidates) for c in dataset.cases), "repetitions": args.repetitions,
    }
    if args.validate_only:
        print(json.dumps(metadata, ensure_ascii=False, indent=2))
        return 0
    if dataset.label_status == "provisional_ai" and not args.allow_provisional:
        parser.error("Pilot labels require human review; use --allow-provisional for exploratory evaluation only.")
    if not lab.llm_service.GROQ_API_KEY:
        parser.error("GROQ_API_KEY is required for live evaluation.")
    if args.output and args.output.exists():
        parser.error("Output already exists. Choose a new path to preserve the previous experiment.")
    print(json.dumps(metadata, ensure_ascii=False, indent=2), flush=True)
    results = asyncio.run(run_dataset(dataset, args.repetitions, args.delay))
    summary = summarize(results)
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        # Avoid silently overwriting an earlier experiment.
        with args.output.open("x", encoding="utf-8") as f:
            json.dump({"metadata": metadata, "summary": summary, "results": results}, f,
                      ensure_ascii=False, indent=2)
    return 0 if summary["exact_case_matches"] == summary["case_runs"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
