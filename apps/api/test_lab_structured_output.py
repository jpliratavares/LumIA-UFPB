"""Provider/schema boundary tests without a real Groq key or model."""
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from fastapi import HTTPException

from app.services import dev_lab_service as lab, llm_service


def completion(content, finish_reason="stop", refusal=None):
    return SimpleNamespace(choices=[SimpleNamespace(
        finish_reason=finish_reason,
        message=SimpleNamespace(content=content, refusal=refusal),
    )])


class StructuredOutputTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.calls = []
        self.responses = []
        outer = self

        class Completions:
            async def create(self, **kwargs):
                outer.calls.append(kwargs)
                result = outer.responses.pop(0)
                if isinstance(result, Exception):
                    raise result
                return result

        self.client = SimpleNamespace(chat=SimpleNamespace(completions=Completions()))
        for name, value in [("GROQ_MODEL", "openai/gpt-oss-20b"),
                            ("_get_groq_client", lambda: self.client)]:
            patcher = patch.object(llm_service, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    async def request(self, schema=lab.Generation):
        return await lab._structured("JSON only", {"objective": "Produto vetorial"}, schema)

    def test_nested_schema_is_closed_and_all_fields_are_required(self):
        def check(node):
            if isinstance(node, dict):
                self.assertNotIn("default", node)
                if "properties" in node:
                    self.assertEqual(set(node["required"]), set(node["properties"]))
                    self.assertIs(node["additionalProperties"], False)
                for v in node.values():
                    check(v)
            elif isinstance(node, list):
                for v in node:
                    check(v)
        for schema in [lab.ObjectiveSearchPlan, lab.Generation, lab.ObjectiveReview, lab.Turn]:
            check(lab._strict_json_schema(schema))

    async def test_truncated_output_retries_with_larger_completion_budget(self):
        self.responses = [completion('{"questions":[', "length"), completion('{"questions":[]}')]
        result = await self.request()
        self.assertEqual(result.questions, [])
        self.assertEqual(len(self.calls), 2)
        first, second = self.calls
        self.assertEqual(first["response_format"]["type"], "json_schema")
        self.assertIs(first["response_format"]["json_schema"]["strict"], True)
        self.assertEqual(first["response_format"]["json_schema"]["name"], "Generation")
        self.assertEqual(first["reasoning_effort"], "low")
        self.assertEqual(first["max_completion_tokens"], 4096)
        self.assertEqual(second["max_completion_tokens"], 8192)
        self.assertNotIn("max_tokens", first)

    async def test_invalid_schema_retries_and_preserves_review(self):
        self.responses = [
            completion('{"objective_supported":"false","question_reviews":[]}'),
            completion('{"objective_supported":false,"question_reviews":[]}'),
        ]
        result = await self.request(lab.ObjectiveReview)
        self.assertIs(result.objective_supported, False)
        self.assertEqual(len(self.calls), 2)
        self.assertEqual(self.calls[0]["max_completion_tokens"], 2048)

    async def test_review_requires_all_three_boolean_dimensions(self):
        self.responses = [
            completion('{"objective_supported":true,"question_reviews":[{"index":1,"semantic_relevance":true,"documentary_support":true}]}'),
            completion('{"objective_supported":true,"question_reviews":[{"index":1,"semantic_relevance":true,"documentary_support":true,"pedagogical_scope":false}]}'),
        ]
        result = await self.request(lab.ObjectiveReview)
        self.assertFalse(result.question_reviews[0].pedagogical_scope)
        self.assertEqual(len(self.calls), 2)

    async def test_provider_json_validation_failure_retries(self):
        class BadJSON(Exception):
            status_code = 400
            body = {"error": {"code": "json_validate_failed", "failed_generation": "do not log this"}}
        self.responses = [BadJSON(), completion('{"questions":[]}')]
        self.assertEqual((await self.request()).questions, [])
        self.assertEqual(len(self.calls), 2)

    async def test_invalid_twice_is_technical_error_not_corpus_abstention(self):
        self.responses = [completion("not JSON"), completion(None)]
        with self.assertRaises(HTTPException) as ctx:
            await self.request()
        self.assertEqual(ctx.exception.status_code, 502)
        self.assertIn("duas tentativas", ctx.exception.detail)
        self.assertEqual(len(self.calls), 2)

    async def test_timeout_and_refusal_are_not_misclassified_as_missing_material(self):
        self.responses = [TimeoutError(), completion(None, refusal="refused")]
        with self.assertRaises(HTTPException) as timeout:
            await self.request()
        self.assertEqual(timeout.exception.status_code, 504)
        self.assertEqual(len(self.calls), 1)
        with self.assertRaises(HTTPException) as refusal:
            await self.request()
        self.assertEqual(refusal.exception.status_code, 502)
        self.assertEqual(len(self.calls), 2)

    async def test_other_models_use_json_object_mode(self):
        self.responses = [completion('{"questions":[]}')]
        with patch.object(llm_service, "GROQ_MODEL", "llama-test"):
            await self.request()
        self.assertEqual(self.calls[0]["response_format"], {"type": "json_object"})
        self.assertNotIn("reasoning_effort", self.calls[0])

    async def test_existing_plain_chat_request_unchanged(self):
        self.responses = [completion("normal answer")]
        self.assertEqual(await llm_service._call_groq(self.client, [], max_tokens=150), "normal answer")
        self.assertEqual(self.calls[0]["max_tokens"], 150)
        self.assertNotIn("response_format", self.calls[0])
        self.assertNotIn("reasoning_effort", self.calls[0])


if __name__ == "__main__":
    unittest.main()
