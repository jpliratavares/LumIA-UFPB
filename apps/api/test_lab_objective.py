"""Objective-specific RAG and abstention tests; no live inference required."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi import HTTPException

from app.services import dev_lab_service as lab


class ObjectiveTest(unittest.IsolatedAsyncioTestCase):
    subject = "CALCULO_VETORIAL"
    objective = "Entender produto vetorial"

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.directory = self.root / "shared" / self.subject
        self.directory.mkdir(parents=True)
        (self.directory / "VET-ebook.pdf").write_bytes(b"test material")
        self.source = f"{self.subject}/VET-ebook.pdf"
        self.generic = "Um vetor unitário possui norma igual a um."
        self.cross = "O produto vetorial de dois vetores em três dimensões é perpendicular a ambos."
        self.responses = []
        self.calls = []
        self.chunks = []
        self.semantic_hits = []
        self.db = self.root / "_dev_lab" / "sessions.sqlite3"
        outer = self

        class Store:
            @property
            def chunks(self):
                return outer.chunks

            def search(self, query, **kwargs):
                assert kwargs["source_filter"] == {outer.source}
                return outer.semantic_hits

        async def groq(client, messages, **kwargs):
            self.calls.append(json.loads(messages[-1]["content"]))
            return json.dumps(self.responses.pop(0), ensure_ascii=False)

        for target, name, value in [
            (lab, "DATA_DIR", self.root), (lab, "DB_PATH", self.db),
            (lab.llm_service, "GROQ_API_KEY", "test-only"),
            (lab.llm_service, "_get_groq_client", lambda: object()),
            (lab.llm_service, "_call_groq", groq),
            (lab.rag_service, "_get_shared_store", lambda s: (Store(), {})),
        ]:
            patcher = patch.object(target, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def hit(self, text, source=None):
        return {"text": text, "source": source or self.source}

    def question(self, text, quote, source_index=1):
        return {"question": text, "objective": self.objective, "grounding_quote": quote,
                "source_index": source_index, "intended_dok": 2}

    async def create(self):
        return await lab.create("developer.lumia", self.subject, self.objective, "live")

    async def assert_abstention(self, code):
        with self.assertRaises(HTTPException) as ctx:
            await self.create()
        self.assertEqual(ctx.exception.status_code, 422)
        self.assertEqual(ctx.exception.detail["code"], code)
        self.assertFalse(self.db.exists(), "Abstention must not create a lab session")

    async def test_empty_retrieval_abstains_without_inference(self):
        await self.assert_abstention("objective_unsupported")
        self.assertEqual(self.calls, [])

    async def test_generation_abstains_for_unrelated_material(self):
        self.semantic_hits = [self.hit(self.generic)]
        self.responses = [{"questions": []}]
        await self.assert_abstention("objective_unsupported")
        self.assertEqual(len(self.calls), 1)

    async def test_review_rejects_screenshot_style_adjacent_question(self):
        self.semantic_hits = [self.hit(self.generic)]
        self.responses = [
            {"questions": [self.question("Qual é a norma de um vetor unitário?", self.generic)]},
            {"objective_supported": False, "approved_question_indices": []},
        ]
        await self.assert_abstention("objective_unsupported")
        self.assertEqual(len(self.calls), 2)

    async def test_invented_quote_never_passes(self):
        self.semantic_hits = [self.hit(self.generic)]
        self.responses = [{"questions": [self.question("O que é produto vetorial?", self.cross)]}]
        await self.assert_abstention("objective_unverified")
        self.assertEqual(len(self.calls), 1)

    async def test_lexical_supplement_and_independent_review_keep_only_direct_question(self):
        self.semantic_hits = [self.hit(self.generic)]
        self.chunks = [self.hit(self.cross), self.hit("produto vetorial", f"{self.subject}/_debug.html")]
        self.responses = [
            {"questions": [
                self.question("Como determinar a direção do produto vetorial?", self.cross),
                self.question("Qual é a norma de um vetor unitário?", self.generic, 2),
                self.question("Citação inexistente", "Invented reference"),
            ]},
            {"objective_supported": True, "approved_question_indices": [1]},
        ]
        session = await self.create()
        self.assertEqual(len(session["questions"]), 1)
        self.assertEqual(session["questions"][0]["grounding_quote"], self.cross)
        self.assertEqual(self.calls[0]["sources"], [
            {"source": "VET-ebook.pdf", "text": self.cross},
            {"source": "VET-ebook.pdf", "text": self.generic},
        ])
        self.assertEqual(len(self.calls[1]["questions"]), 2)
        self.assertEqual(session["protocol"], "experimental-v2")
        self.assertTrue(self.db.exists())

    async def test_supported_objective_with_no_aligned_questions_abstains(self):
        self.semantic_hits = [self.hit(self.cross)]
        self.responses = [
            {"questions": [self.question("Qual é a norma de um vetor unitário?", self.cross)]},
            {"objective_supported": True, "approved_question_indices": []},
        ]
        await self.assert_abstention("objective_unverified")


if __name__ == "__main__":
    unittest.main()
