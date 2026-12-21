import asyncio
import json
import unittest
from pathlib import Path
from unittest.mock import AsyncMock

from pydantic import ValidationError

from app.services import alpha_sufficiency as alpha
from app.services.dok_evidence_experiment import DecisionRule

PILOT = Path(__file__).parent / "benchmarks/alpha/pilot.json"


class AlphaTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.pilot = alpha.Pilot.model_validate_json(PILOT.read_text(encoding="utf8"))
        self.case = self.pilot.make_case(self.pilot.cases[0])
        self.case.rules = [DecisionRule(id="synthetic", level=2, requires={"representar": "supported"})]
        self.general = [self.review(c.id) for c in self.case.criteria]
        self.provider = AsyncMock()

    def review(self, key, status="supported"):
        return dict(criterion_id=key, status=status, rationale="Teste de protocolo",
                    citations=[dict(source_id="q", quote=self.case.sources[0].text)])

    async def run_route(self, sufficient=True, extra=None, final=True):
        outputs = [dict(reviews=self.general, sufficient=sufficient, reason="Avaliação inicial")]
        if extra is not None:
            outputs.append(dict(reviews=extra, sufficient=final, reason="Reavaliação"))
        async def respond(prompt, payload, schema):
            self.assertNotIn("rules", payload)
            self.assertNotIn("expected_sufficient", json.dumps(payload))
            return schema.model_validate(outputs.pop(0))
        self.provider.side_effect = respond
        return await alpha.run(self.case, structured=self.provider)

    async def test_fast_path(self):
        r = await self.run_route()
        self.assertEqual((r.specific, r.decision.level, self.provider.await_count), ([], 2, 1))
        self.assertTrue(r.initial_pass)

    async def test_invalid_quote_veto_and_repair(self):
        self.general[0]["citations"][0]["quote"] = "inventada"
        r = await self.run_route(extra=[self.review("justificar"), self.review(alpha.EXTRA, "contradicted")])
        self.assertFalse(r.initial_pass)
        self.assertEqual(r.initial[0].validation, "invalid_citation")
        self.assertEqual(r.decision.level, 2)
        self.assertEqual(self.provider.await_count, 2)

    async def test_new_requirement_blocks_unmapped_score(self):
        r = await self.run_route(False, [self.review(alpha.EXTRA)])
        self.assertIsNone(r.decision)
        self.assertEqual(r.outcome, "unmapped_requirement")

    async def test_two_stages_max(self):
        for status, final in [("insufficient", True), ("contradicted", False)]:
            self.provider.reset_mock()
            r = await self.run_route(False, [self.review(alpha.EXTRA, status)], final)
            self.assertIsNone(r.decision)
            self.assertEqual(self.provider.await_count, 2)

    async def test_invalid_secondary_citation(self):
        item = self.review(alpha.EXTRA, "contradicted")
        item["citations"] = []
        r = await self.run_route(False, [item])
        self.assertIsNone(r.decision)

    async def test_unresolved_general_blocks_score(self):
        self.general[1]["status"] = "insufficient"
        r = await self.run_route(extra=[self.review("representar", "insufficient"),
                                        self.review(alpha.EXTRA, "contradicted")])
        self.assertIsNone(r.decision)

    async def test_bad_protocol(self):
        with self.assertRaises(ValidationError):
            await self.run_route("true")
        with self.assertRaises(ValueError):
            await self.run_route(False, [self.review("representar")])
        self.general.pop()
        with self.assertRaises(ValueError):
            await self.run_route()

    async def test_no_rules_is_separate(self):
        self.case.rules = []
        r = await self.run_route()
        self.assertTrue(r.initial_pass)
        self.assertEqual(r.decision.reason, "no_rules")

    async def test_provider_failure(self):
        with self.assertRaises(TimeoutError):
            await alpha.run(self.case, structured=AsyncMock(side_effect=TimeoutError))

    async def test_boundaries(self):
        self.case.target = "student"
        with self.assertRaises(ValueError):
            await alpha.run(self.case, structured=self.provider)
        self.provider.assert_not_called()

    def test_metrics(self):
        self.assertIsNone(alpha.metrics([])["precision"])
        self.assertIsNone(alpha.metrics([(True, True)])["fpr"])
        m = alpha.metrics([(True, True), (False, True), (False, False), (False, False)])
        self.assertEqual((m["precision"], m["fpr"], m["fp"]), (0.5, 1/3, 1))

    async def test_pilot_through_lab_adapter(self):
        from unittest.mock import patch
        from app.services import llm_service

        async def fake(client, messages, **kwargs):
            payload = json.loads(messages[1]["content"])
            self.assertNotIn("expected_sufficient", payload)
            self.assertNotIn("rules", payload)
            task = payload["sources"][0]["text"]
            # Simulate two false positive declarations, one with a fabricated quote.
            reviews = [dict(criterion_id=c["id"], status="supported",
                            citations=[dict(source_id="q", quote=task)], rationale="simulado")
                       for c in payload["criteria"]]
            if "Calcule" in task and "initial" not in payload:
                reviews[0]["citations"][0]["quote"] = "trecho inexistente"
            return json.dumps(dict(sufficient=True, reason="simulado", reviews=reviews))

        with patch.object(llm_service, "_get_groq_client", return_value=object()), \
                patch.object(llm_service, "_call_groq", side_effect=fake) as provider:
            report = await alpha.benchmark(self.pilot)
        self.assertEqual(provider.await_count, 5)
        self.assertEqual(report["metrics"]["declared"]["fp"], 2)
        self.assertEqual(report["metrics"]["initial_pass"]["fp"], 1)
        self.assertEqual(report["results"]["grafico-calculo"]["outcome"], "unmapped_requirement")

    async def test_no_reviewer_on_secondary_failure(self):
        self.provider.side_effect = [
            alpha.Assessment(reviews=self.general, sufficient=False, reason="lacuna"),
            TimeoutError(),
        ]
        with self.assertRaises(TimeoutError):
            await alpha.run(self.case, structured=self.provider)
        self.assertEqual(self.provider.await_count, 2)

    async def test_v1_parallel_isolated_questions(self):
        started = set()
        both = asyncio.Event()

        async def respond(prompt, payload, schema):
            self.assertEqual(set(payload), {"target", "criteria", "sources"})
            started.add(schema)
            if len(started) == 2:
                both.set()
            await asyncio.wait_for(both.wait(), timeout=2)
            if schema is alpha.Coverage:
                return schema(sufficient=True, reason="Só gráfico",
                              citations=self.review("x")["citations"])
            self.assertIs(schema, alpha.EvidenceExtraction)
            return schema(reviews=self.general)

        r = await alpha.run(self.case, version="v1", structured=respond)
        self.assertTrue(r.initial_pass)
        self.assertEqual(r.coverage.validation, "literal_verified")
        self.assertEqual(r.specific, [])

    async def test_v1_gate_and_conditional_recovery(self):
        for sufficient, quote, unknown in [(False, "gráfico", False),
                                           (True, "inventada", False),
                                           (True, "gráfico", True)]:
            with self.subTest(sufficient=sufficient, quote=quote, unknown=unknown):
                calls = []
                async def respond(prompt, payload, schema):
                    calls.append(schema)
                    if schema is alpha.Coverage:
                        return schema(sufficient=sufficient, reason="Verificar cobertura",
                                      citations=[dict(source_id="q", quote=quote)])
                    if schema is alpha.EvidenceExtraction:
                        if unknown:
                            self.general[0]["status"] = "insufficient"
                        return schema(reviews=self.general)
                    return schema(sufficient=False, reason="Pendente", reviews=[
                        self.review(c["id"], "insufficient") for c in payload["criteria"]])

                r = await alpha.run(self.case, version="v1", structured=respond)
                self.assertEqual(len(calls), 3)
                self.assertFalse(r.initial_pass)
                self.assertEqual(r.declared, sufficient)
                self.assertIsNone(r.decision)

    async def test_v1_provider_failure_cancels_sibling(self):
        stopped = asyncio.Event()

        async def respond(prompt, payload, schema):
            if schema is alpha.Coverage:
                raise TimeoutError()
            try:
                await asyncio.Event().wait()
            finally:
                stopped.set()

        with self.assertRaises(TimeoutError):
            await alpha.run(self.case, version="v1", structured=respond)
        self.assertTrue(stopped.is_set())

    async def test_v1_pilot_with_mocked_transport(self):
        from unittest.mock import patch
        from app.services import llm_service

        async def fake(client, messages, **kwargs):
            payload = json.loads(messages[1]["content"])
            self.assertNotIn("expected_sufficient", payload)
            task = payload["sources"][0]["text"]
            citations = [dict(source_id="q", quote=task)]
            if "exclusivamente a cobertura" in messages[0]["content"]:
                return json.dumps(dict(sufficient=True, reason="Simulado", citations=citations))
            return json.dumps(dict(reviews=[
                dict(criterion_id=c["id"], status="supported", citations=citations,
                     rationale="Simulado") for c in payload["criteria"]]))

        with patch.object(llm_service, "_get_groq_client", return_value=object()), \
                patch.object(llm_service, "_call_groq", side_effect=fake) as provider:
            report = await alpha.benchmark(self.pilot, version="v1")
        self.assertEqual(provider.await_count, 8)
        self.assertEqual(report["metrics"]["initial_pass"]["fp"], 2)
