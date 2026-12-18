"""Offline validation of the dataset and the evaluation harness (no inference)."""
import unittest
from unittest.mock import AsyncMock, patch

from fastapi import HTTPException
from pydantic import ValidationError

import pedagogical_scope_benchmark as bench


class DatasetTest(unittest.TestCase):
    def test_splits_are_valid_and_pilot_is_provisional(self):
        regression = bench.load_dataset(bench.DATASETS / "regression.json")
        pilot = bench.load_dataset(bench.DATASETS / "pilot.json")
        self.assertEqual(regression.label_status, "developer_agreed_regression")
        self.assertEqual(pilot.label_status, "provisional_ai")
        self.assertTrue(pilot.synthetic)
        self.assertFalse({c.case_id for c in regression.cases} & {c.case_id for c in pilot.cases})
        regression_questions = {c.input.question for case in regression.cases for c in case.candidates}
        self.assertFalse(regression_questions & {c.input.question for case in pilot.cases for c in case.candidates})
        self.assertGreater(len({c.subject for c in pilot.cases}), 1)
        self.assertTrue(any(c.expected_outcome == "objective_unsupported" for c in pilot.cases))
        self.assertTrue(any(c.expected_outcome == "objective_unverified" for c in pilot.cases))

    def test_rejects_nonliteral_or_out_of_range_citation(self):
        data = bench.load_dataset(bench.DATASETS / "regression.json").model_dump()
        for changes in [{"grounding_quote": "not in the passage"}, {"source_index": 99}]:
            with self.subTest(changes=changes):
                modified = bench.Dataset.model_validate(data).model_dump()
                modified["cases"][0]["candidates"][0]["input"].update(changes)
                with self.assertRaises(ValidationError):
                    bench.Dataset.model_validate(modified, strict=True)

    def test_rejects_contrast_without_decision_flip(self):
        data = bench.load_dataset(bench.DATASETS / "regression.json").model_dump()
        data["cases"][0]["candidates"][1]["expected"]["pedagogical_scope"] = True
        with self.assertRaises(ValidationError):
            bench.Dataset.model_validate(data, strict=True)


class HarnessTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.regression = bench.load_dataset(bench.DATASETS / "regression.json")
        self.pilot = bench.load_dataset(bench.DATASETS / "pilot.json")

    async def test_only_model_input_reaches_reviewer(self):
        case = self.regression.cases[0]
        async def reviewer(subject, objective, sources, candidates):
            self.assertEqual(subject, case.subject)
            self.assertEqual(objective, case.objective)
            self.assertEqual(sources, [s.model_dump() for s in case.sources])
            self.assertEqual([c.model_dump() for c in candidates], [c.input.model_dump() for c in case.candidates])
            self.assertFalse(any("expected" in c.model_dump() for c in candidates))
            return candidates[:1]
        with patch.object(bench.lab, "_review_objective_questions", reviewer):
            result = await bench.evaluate_case(case)
        self.assertTrue(result["matched"])
        self.assertEqual(result["observed_ids"], ["definition"])

    async def test_metrics_count_scope_false_accepts_and_keep_technical_errors_separate(self):
        first, second = self.regression.cases
        unsupported = next(c for c in self.pilot.cases if c.expected_outcome == "objective_unsupported")
        with patch.object(bench.lab, "_review_objective_questions", AsyncMock(side_effect=[
            [c.input for c in first.candidates], [second.candidates[0].input],
            HTTPException(502, "provider error"),
        ])):
            results = [await bench.evaluate_case(c) for c in (first, second, unsupported)]
        summary = bench.summarize(results)
        self.assertEqual(summary["confusion_matrix"], {"tp": 2, "tn": 0, "fp": 1, "fn": 0, "unresolved": 1})
        self.assertEqual(summary["scope_only_false_accepts"], 1)
        self.assertEqual(summary["technical_error_cases"], 1)
        self.assertEqual(summary["contrast_group_runs"], 1)
        self.assertEqual(summary["contrast_group_matches"], 0)

    async def test_abstention_reason_is_part_of_expected_outcome(self):
        case = next(c for c in self.pilot.cases if c.expected_outcome == "objective_unsupported")
        with patch.object(bench.lab, "_review_objective_questions", AsyncMock(side_effect=[
            HTTPException(422, {"code": "objective_unsupported"}),
            HTTPException(422, {"code": "objective_unverified"}),
        ])):
            correct = await bench.evaluate_case(case)
            wrong = await bench.evaluate_case(case)
        self.assertTrue(correct["matched"])
        self.assertFalse(wrong["matched"])
        self.assertEqual(wrong["observed_ids"], [])
        self.assertIsNone(wrong["technical_error"])


if __name__ == "__main__":
    unittest.main()
