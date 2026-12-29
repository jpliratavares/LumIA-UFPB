import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from app.services import alpha_catalog as catalog
from app.services.alpha_sufficiency import Pilot, benchmark
from app.services.alpha_v21 import Assessment, Mapping, Plan


class CatalogPilot(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        pilot = Pilot.model_validate_json((Path(__file__).parent /
            "benchmarks/alpha/pilot.json").read_text(encoding="utf8"))
        self.pilot = pilot.model_copy(update={"cases": pilot.cases[:1]})
        self.text = pilot.cases[0].task
        self.tree = Plan(status="supported", rationale="one",
                         leaves=[dict(description="Representar", quote=self.text)], groups=[])
        self.source = "q"
        self.status = "supported"
        self.calls = []

    async def provider(self, prompt, data, schema):
        self.calls.append((prompt, data))
        if schema is Plan:
            return self.tree
        if schema is Assessment:
            return Assessment(status="supported", rationale="one")
        if schema is Mapping:
            return Mapping(matches=[dict(combination_id=i, rationale="simulado",
                status=self.status if i == 1 else "insufficient") for i in range(7)])
        return schema(reviews=[dict(criterion_id=c["id"], status="supported", rationale="teste",
            citations=[dict(source_id=self.source if c["id"] == "representar" else "q",
                            quote=self.text)]) for c in data["criteria"]])

    async def run_one(self, version="v2.2", directory=None):
        report = await benchmark(self.pilot, structured=self.provider, version=version,
                                 trace_dir=directory, model="mock")
        return next(iter(report["results"].values()))

    async def test_isolation(self):
        r = await self.run_one()
        self.assertTrue(r["initial_pass"])
        self.assertEqual(r["review_queue"], [])
        self.assertEqual(len(self.calls), 4)
        for (prompt, data), stage in zip(self.calls, ["structure", "atomicity", "criteria", "mapping"]):
            for rule in catalog.RULES:
                if rule.instruction:
                    self.assertEqual(rule.instruction in prompt, stage in rule.stages)
            self.assertNotIn("occurrences", data)
        self.calls.clear()
        control = await self.run_one("v2.1")
        self.assertNotIn("occurrences", control)
        for prompt, _ in self.calls:
            self.assertFalse(any(r.instruction in prompt for r in catalog.RULES if r.instruction))

    async def test_all_violations(self):
        self.tree = Plan(status="supported", rationale="two", groups=[],
                         leaves=[dict(description=s, quote=s) for s in ["fake", "fabricated"]])
        r = await self.run_one()
        self.assertEqual(r["error_counts"], {"ERR-EXT-002": 2, "ERR-LOG-001": 1})
        self.assertEqual(len({e["event_id"] for e in r["occurrences"]}), 3)
        self.assertEqual(r["reason"], "invalid_leaf")
        self.assertEqual(len(self.calls), 1)

    async def test_invalid_focus_and_export(self):
        self.source = "focus"
        with TemporaryDirectory() as d:
            r = await self.run_one(directory=Path(d))
            self.assertEqual(r["routes"][0]["state"], "unverified_members")
            folder = Path(d) / r["execution_id"]
            event = json.loads((folder / "events.jsonl").read_text(encoding="utf8"))
            self.assertEqual(event["error_id"], "ERR-EVD-001")
            self.assertEqual(event["model"], "mock")
            self.assertIn("ERR-EVD-001", (folder / "report.md").read_text(encoding="utf8"))
            snap = json.loads((folder / "execution.json").read_text(encoding="utf8"))
            self.assertEqual(snap["catalog_sha256"], catalog.DIGEST)
            self.assertEqual(snap["architecture"], "v2.2")
        self.source = "q"
        fresh = await self.run_one()
        self.assertNotEqual(fresh["execution_id"], r["execution_id"])
        self.assertEqual(fresh["occurrences"], [])

    async def test_uncertainty_is_not_an_error(self):
        self.status = "insufficient"
        r = await self.run_one()
        self.assertEqual(r["review_queue"][0]["candidate_id"], "ERR-MAP-001")
        self.assertEqual(r["error_counts"], {})
        self.assertEqual(r["outcome"], "insufficient")

    async def test_failure_keeps_trace(self):
        async def timeout(*args):
            raise TimeoutError("private details")
        self.provider = timeout
        with TemporaryDirectory() as d:
            with self.assertRaises(TimeoutError):
                await self.run_one(directory=Path(d))
            raw = next(Path(d).glob("*/execution.json")).read_text(encoding="utf8")
            self.assertNotIn("private details", raw)
            self.assertEqual(json.loads(raw)["outcome"], "technical_error")
            self.assertIn("ERR-SYS-001", raw)

    def test_ids(self):
        self.assertEqual(len(catalog.BY_ID), len(catalog.RULES))
        for code in catalog.BY_ID:
            self.assertRegex(code, r"^ERR-(EXT|ATM|LOG|EVD|MAP|DET|CTX|SYS)-[0-9]{3}$")
