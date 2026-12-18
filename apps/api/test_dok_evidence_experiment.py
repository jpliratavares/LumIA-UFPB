import unittest
from unittest.mock import AsyncMock, patch

from pydantic import ValidationError

from app.services import dok_evidence_experiment as exp


def case(*, target="task", rules=True):
    return exp.ExperimentCase(
        rubric_version="synthetic-test-v0", target=target,
        criteria=[
            exp.Criterion(id="recall", description="Synthetic recall criterion"),
            exp.Criterion(id="strategy", description="Synthetic strategy criterion"),
        ],
        sources=[
            exp.Source(id="q", kind="task", text="Qual é a definição?"),
            exp.Source(id="s", kind="student", text="A minha resposta."),
            exp.Source(id="m", kind="material", text="O texto explica.\nA definição está aqui."),
            exp.Source(id="a", kind="assistant", text="A resposta correta é esta."),
        ],
        rules=[
            exp.DecisionRule(id="low", level=1, requires={"recall": "supported", "strategy": "contradicted"}),
            exp.DecisionRule(id="high", level=3, requires={"strategy": "supported"}),
        ] if rules else [],
    )


def review(criterion, status="supported", source="q", quote="Qual é a definição?"):
    return exp.CriterionReview(criterion_id=criterion, status=status, rationale="Synthetic rationale",
                               citations=[exp.Citation(source_id=source, quote=quote)] if source else [])


def evaluate(config, *reviews):
    validated = exp.validate_evidence(config, exp.EvidenceExtraction(reviews=list(reviews)))
    return validated, exp.decide(config, validated)


class EvidenceExperimentTest(unittest.TestCase):
    def test_explicit_rule_match(self):
        validated, decision = evaluate(case(), review("recall"), review("strategy", "contradicted"))
        self.assertEqual(decision.level, 1)
        self.assertEqual(decision.reason, "unique_level")
        self.assertEqual(validated[0].validation, "literal_verified")

    def test_uncertain_is_not_contradicted(self):
        _, decision = evaluate(case(), review("recall"), review("strategy", "insufficient", source=None))
        self.assertIsNone(decision.level)
        self.assertEqual(decision.reason, "insufficient")

    def test_fabricated_quote_is_downgraded(self):
        validated, decision = evaluate(case(), review("recall"),
                                       review("strategy", "contradicted", quote="Invented quote"))
        self.assertEqual(validated[1].review.status, "contradicted")
        self.assertEqual(validated[1].effective_status, "insufficient")
        self.assertEqual(validated[1].validation, "invalid_citation")
        self.assertIsNone(decision.level)

    def test_unknown_source_and_blank_quote(self):
        for item in [review("recall", source="missing"), review("recall", quote="   ")]:
            validated, _ = evaluate(case(), item, review("strategy", "insufficient", source=None))
            self.assertEqual(validated[0].validation, "invalid_citation")

    def test_non_verbatim_quote_does_not_pass(self):
        validated, _ = evaluate(case(), review("recall", quote="QUAL É A DEFINIÇÃO?"),
                                review("strategy", "insufficient", source=None))
        self.assertEqual(validated[0].validation, "invalid_citation")

    def test_pdf_whitespace_normalization(self):
        item = review("recall")
        item.citations.append(exp.Citation(source_id="m", quote="explica. A definição"))
        validated, _ = evaluate(case(), item, review("strategy", "contradicted"))
        self.assertEqual(validated[0].validation, "literal_verified")

    def test_missing_citation(self):
        validated, _ = evaluate(case(), review("recall", source=None),
                                review("strategy", "insufficient", source=None))
        self.assertEqual(validated[0].validation, "missing_citation")

    def test_material_and_assistant_do_not_substitute_student_evidence(self):
        for source, quote in [("m", "O texto explica."), ("a", "A resposta correta é esta."),
                              ("q", "Qual é a definição?")]:
            validated, decision = evaluate(case(target="student"), review("recall", source=source, quote=quote),
                                           review("strategy", "insufficient", source=None))
            self.assertEqual(validated[0].validation, "missing_target_evidence")
            self.assertIsNone(decision.level)

    def test_student_evidence_allowed_in_separate_target(self):
        validated, _ = evaluate(case(target="student"),
                                review("recall", source="s", quote="A minha resposta."),
                                review("strategy", "insufficient", source=None))
        self.assertEqual(validated[0].validation, "literal_verified")

    def test_missing_duplicate_and_unknown_criteria_are_protocol_errors(self):
        for items in [(review("recall"),), (review("recall"), review("recall")),
                      (review("recall"), review("unknown"))]:
            with self.assertRaisesRegex(ValueError, "exactly once"):
                evaluate(case(), *items)

    def test_rejects_boolean_statuses(self):
        with self.assertRaises(ValidationError):
            exp.CriterionReview(criterion_id="recall", status=True, citations=[], rationale="test")

    def test_rule_level_rejects_boolean_and_float(self):
        for invalid in (True, 1.0):
            with self.assertRaises(ValidationError):
                exp.DecisionRule(id="bad", level=invalid, requires={"recall": "supported"})

    def test_no_rules_no_implicit_score(self):
        _, decision = evaluate(case(rules=False), review("recall"), review("strategy", "contradicted"))
        self.assertEqual(decision.reason, "no_rules")
        self.assertIsNone(decision.level)

    def test_conflicting_and_still_possible_rules(self):
        config = case()
        config.rules[0] = exp.DecisionRule(id="low", level=1, requires={"recall": "supported"})
        _, decision = evaluate(config, review("recall"), review("strategy"))
        self.assertEqual(decision.reason, "conflicting")
        self.assertIsNone(decision.level)
        _, decision = evaluate(config, review("recall"), review("strategy", "insufficient", source=None))
        self.assertEqual(decision.reason, "insufficient")
        self.assertIsNone(decision.level)

    def test_invalid_rule_reference(self):
        config = case()
        config.rules.append(exp.DecisionRule(id="bad", level=4, requires={"typo": "supported"}))
        with self.assertRaisesRegex(ValueError, "Unknown criterion"):
            exp.validate_case(config)


class ExtractionBoundaryTest(unittest.IsolatedAsyncioTestCase):
    async def test_model_gets_criteria_sources_not_rules_or_score(self):
        async def structured(prompt, payload, schema):
            self.assertEqual(set(payload), {"target", "criteria", "sources"})
            self.assertIs(schema, exp.EvidenceExtraction)
            self.assertNotIn("level", schema.model_json_schema()["properties"])
            self.assertIn("Não determine o nível DOK", prompt)
            return schema(reviews=[review("recall"), review("strategy", "contradicted")])
        result = await exp.run_experiment(case(), structured=structured)
        self.assertEqual(result.decision.level, 1)

    async def test_real_lab_adapter_with_mocked_provider(self):
        from app.services import llm_service
        extraction = exp.EvidenceExtraction(reviews=[review("recall"), review("strategy", "contradicted")])
        fake_call = AsyncMock(return_value=extraction.model_dump_json())
        with patch.object(llm_service, "GROQ_MODEL", "openai/gpt-oss-20b"), \
             patch.object(llm_service, "_get_groq_client", return_value=object()), \
             patch.object(llm_service, "_call_groq", fake_call):
            result = await exp.run_experiment(case())
        self.assertEqual(result.decision.level, 1)
        kwargs = fake_call.await_args.kwargs
        self.assertEqual(kwargs["response_format"]["type"], "json_schema")
        self.assertIs(kwargs["response_format"]["json_schema"]["strict"], True)

    async def test_provider_error_not_converted_into_abstention(self):
        async def structured(*args):
            raise RuntimeError("synthetic provider failure")
        with self.assertRaisesRegex(RuntimeError, "provider failure"):
            await exp.run_experiment(case(), structured=structured)


if __name__ == "__main__":
    unittest.main()
