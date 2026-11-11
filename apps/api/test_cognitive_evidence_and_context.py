"""Regression tests for the provisional evidence and contextual DOK pipeline."""
import asyncio
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))

from app.prompts.dok import build_dok_messages
from app.services.cognitive_evidence_service import assess_evidence
from app.services.context_reranker import select_dok_history


class EvidenceTests(unittest.TestCase):
    def test_bare_solve_request_has_insufficient_evidence(self):
        result = assess_evidence("Resolva 2x + 4 = 10")
        self.assertEqual(result.intent, "solve_request")
        self.assertEqual(result.sufficiency, "insufficient")
        self.assertEqual(result.strategy, "analogous_example")

    def test_attempt_is_distinct_from_request(self):
        result = assess_evidence("Tentei subtrair 4 e encontrei x = 6. Onde errei?")
        self.assertEqual(result.sufficiency, "partial_evidence")
        self.assertEqual(result.strategy, "feedback_on_attempt")

    def test_declared_difficulty_not_assumed_low_mastery(self):
        result = assess_evidence("Nao entendi por que subtrair dos dois lados")
        self.assertEqual(result.sufficiency, "declared_difficulty")

    def test_generated_answer_is_not_student_evidence(self):
        history = [
            {"role": "assistant", "content": "Eu tentei resolver e encontrei o resultado"},
            {"role": "user", "content": "Resolva o exercicio"}
        ]
        result = assess_evidence("Resolva o exercicio", history)
        self.assertEqual(result.sufficiency, "insufficient")

    def test_previous_attempt_changes_context_status(self):
        history = [
            {"role": "user", "content": "Tentei subtrair quatro"},
            {"role": "assistant", "content": "Explique o proximo passo"},
            {"role": "user", "content": "Resolva essa questao"}
        ]
        result = assess_evidence("Resolva essa questao", history)
        self.assertEqual(result.sufficiency, "context_dependent")

    def test_prompt_uses_prior_context_not_just_current_question(self):
        history = [
            {"role": "user", "content": "Estamos estudando equacoes"},
            {"role": "assistant", "content": "Qual etapa?"},
            {"role": "user", "content": "Por que isso acontece?"}
        ]
        prompt = build_dok_messages("Por que isso acontece?", "Matematica", history)
        self.assertIn("Estamos estudando equacoes", prompt[1]["content"])
        self.assertIn("Pergunta atual: Por que isso acontece?", prompt[1]["content"])


class RerankerTests(unittest.IsolatedAsyncioTestCase):
    async def test_fallback_without_optional_model(self):
        history = [{"role": "user", "content": "Algebra"},
                   {"role": "assistant", "content": "Metodo"},
                   {"role": "user", "content": "E por que?"}]
        with patch.dict(os.environ, {"LUMIA_DOK_RERANKER_ENABLED": "0"}):
            context, source = await select_dok_history("E por que?", history)
        self.assertEqual(source, "recent_history")
        self.assertEqual(len(context), 2)
        self.assertEqual(context[0]["content"], "Algebra")

    async def test_no_model_invocation_for_empty_history(self):
        with patch.dict(os.environ, {"LUMIA_DOK_RERANKER_ENABLED": "1"}):
            context, source = await select_dok_history("Defina x", [{"role": "user", "content": "Defina x"}])
        self.assertEqual(context, [])
        self.assertEqual(source, "recent_history")


if __name__ == "__main__":
    unittest.main()
