import json
import tempfile
import unittest
from pathlib import Path

from app.services.alpha_sufficiency import Pilot, benchmark
from app.services.alpha_v21 import Assessment, Mapping, Plan, check, evaluate, export


def plan(parts, op="AND", cue="e"):
    return Plan(status="supported", rationale="Escopo simulado",
                leaves=[dict(description=p, quote=p) for p in parts],
                groups=[] if len(parts) == 1 else [
                    dict(operator=op, cue=cue, members=[1, 2], rationale="Coordenação")])


class Logic(unittest.IsolatedAsyncioTestCase):
    async def run_case(self, text, tree, atomic="supported", missing=()):
        pilot = Pilot.model_validate_json((Path(__file__).parent /
                    "benchmarks/alpha/pilot.json").read_text(encoding="utf8"))
        sample = pilot.cases[0].model_copy(update={"task": text})
        pilot = pilot.model_copy(update={"cases": [sample]})

        async def provider(prompt, data, schema):
            if schema is Plan:
                self.assertEqual(set(data), {"source"})
                return tree
            if schema is Assessment:
                self.assertEqual(set(data), {"source", "leaf"})
                return Assessment(status=atomic, rationale="Revisão simulada")
            if schema is Mapping:
                self.assertNotIn("status", data)
                return Mapping(matches=[dict(combination_id=i, rationale="Teste",
                    status="supported" if i == 1 and data["requirement"] not in missing
                    else "contradicted") for i in range(7)])
            return schema(reviews=[dict(criterion_id=c["id"], status="supported",
                citations=[dict(source_id="q", quote=text)], rationale="Teste")
                for c in data["criteria"]])

        report = await benchmark(pilot, structured=provider, version="v2.1")
        return report["results"][sample.id]

    async def test_and_gap(self):
        r = await self.run_case("Desenhe e calcule", plan(["Desenhe", "calcule"]),
                                missing=["calcule"])
        self.assertEqual(r["outcome"], "unmapped_requirement")
        self.assertEqual([v["review"]["criterion_id"] for v in r["specific"]], ["e2"])

    async def test_pilot_tambem(self):
        parts = ["Construa um gráfico de barras dos valores A=2, B=4.", "Calcule também a média aritmética."]
        r = await self.run_case(" ".join(parts), plan(parts, cue="também"), missing=parts[1:])
        self.assertFalse(r["initial_pass"])
        self.assertEqual(len(r["routes"]), 2)

    async def test_merged_obligation_blocked(self):
        text = "Desenhe e calcule"
        r = await self.run_case(text, plan([text]), "contradicted")
        self.assertEqual(r["outcome"], "insufficient")
        self.assertEqual(r["routes"][0]["judgments"], [])

    async def test_or_shortcut(self):
        r = await self.run_case("Gráfico ou tabela", plan(["Gráfico", "tabela"], "OR", "ou"),
                                missing=["tabela"])
        self.assertTrue(r["initial_pass"])
        self.assertFalse(r["specific"])

    async def test_single_relation_and_export(self):
        text = "Compare A e B"
        r = await self.run_case(text, plan([text]), "insufficient")
        self.assertEqual(len(r["routes"]), 1)
        self.assertFalse(r["initial_pass"])
        with tempfile.TemporaryDirectory() as temp:
            export({"results": {"case": r}}, Path(temp), "mock")
            path = Path(temp) / r["execution_id"]
            self.assertIn(text, (path / "report.md").read_text(encoding="utf8"))
            self.assertEqual(json.loads((path / "execution.json").read_text(encoding="utf8"))["trace"], r["trace"])

    async def test_invalid_cue(self):
        r = await self.run_case("A e B", plan(["A", "B"], cue="ou"))
        self.assertEqual(r["trace"][-1]["reason"], "invalid_cue")
        self.assertFalse(r["initial_pass"])

    def test_tree(self):
        p = plan(["A", "B", "C"])
        p.groups[0].members = [2, 3]
        p.groups[0].operator = "OR"
        p.groups[0].cue = "ou"
        p.groups.append(p.groups[0].model_copy(update=dict(operator="AND", members=[1, 4], cue="e")))
        self.assertEqual(check(p, "A e (B ou C)"), "valid")
        self.assertIs(evaluate(p, [True, None, True])[-1], True)
        self.assertIsNone(evaluate(p, [True, None, False])[-1])
        self.assertIs(evaluate(p, [False, True, True])[-1], False)
        p.groups[-1].members = [1, 5]
        self.assertEqual(check(p, "A e (B ou C)"), "invalid_reference")
        p.groups[-1].members = [2, 4]
        self.assertEqual(check(p, "A e (B ou C)"), "disconnected_or_reused_node")

    def test_letter_inside_word_is_not_a_connector(self):
        self.assertEqual(check(plan(["Trace", "B"]), "Trace B"), "invalid_cue")

    async def test_ambiguous_scope(self):
        p = plan(["A", "B"])
        p.status = "insufficient"
        r = await self.run_case("A e B", p)
        self.assertEqual(r["reason"], "unresolved_structure")
        self.assertEqual(r["routes"], [])
