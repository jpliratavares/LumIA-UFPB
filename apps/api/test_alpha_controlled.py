import json
import tempfile
import unittest
from pathlib import Path

from app.services.alpha_sufficiency import Pilot, benchmark
from app.services.alpha_v21 import Plan
from benchmarks.alpha.controlled.score import ROOT, read, score


class Controlled(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.pilot = Pilot.model_validate_json((ROOT / "pilot.json").read_bytes())
        self.ref = json.loads((ROOT / "reference.json").read_bytes())

    def test_matched_pairs(self):
        cases = self.pilot.cases
        self.assertEqual(len(cases), 24)
        self.assertEqual(len({c.task for c in cases}), 24)
        self.assertEqual(set(self.ref), {c.id for c in cases})
        for i in range(1, 13):
            a, b = sorted([c for c in cases if self.ref[c.id]["pair"] == i], key=lambda c: len(c.task))
            self.assertTrue(a.expected_sufficient)
            self.assertFalse(b.expected_sufficient)
            self.assertEqual(b.task, a.task + " " + self.ref[b.id]["required_text"][1])
            for c in (a, b):
                self.assertEqual(c.expected_sufficient, self.ref[c.id]["expected_outcome"] == "general")

    async def test_abstention_is_never_a_match(self):
        seen = []
        async def provider(prompt, data, schema):
            self.assertIs(schema, Plan)
            self.assertEqual(list(data), ["source"])
            seen.append(data["source"]["text"])
            return Plan(status="insufficient", rationale="fixture", leaves=[], groups=[])
        with tempfile.TemporaryDirectory() as directory:
            await benchmark(self.pilot, version="v2.2", structured=provider,
                            trace_dir=Path(directory), model="mock")
            rows = list(read(Path(directory)))
        self.assertEqual(seen, [c.task for c in self.pilot.cases])
        self.assertEqual(score(rows)["exact"], 0)
        self.assertEqual(score(rows)["abstained"], 24)
        with self.assertRaises(ValueError):
            score(rows[:-1])
        with self.assertRaises(ValueError):
            score(rows + [dict(rows[0], execution_id="other")])
        for row in rows:
            row["outcome"] = self.ref[row["sample"]]["expected_outcome"]
        self.assertEqual(score(rows)["complete_pairs"], 12)
