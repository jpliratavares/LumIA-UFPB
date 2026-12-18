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
        self.plan_calls = []
        self.plan_terms = []
        self.searched_queries = []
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
                outer.searched_queries.append(query)
                return outer.semantic_hits

        async def groq(client, messages, **kwargs):
            if kwargs["response_format"]["json_schema"]["name"] == "ObjectiveSearchPlan":
                self.plan_calls.append(json.loads(messages[-1]["content"]))
                return json.dumps({"terms": self.plan_terms}, ensure_ascii=False)
            self.calls.append(json.loads(messages[-1]["content"]))
            return json.dumps(self.responses.pop(0), ensure_ascii=False)

        for target, name, value in [
            (lab, "DATA_DIR", self.root), (lab, "DB_PATH", self.db),
            (lab.llm_service, "GROQ_API_KEY", "test-only"),
            (lab.llm_service, "GROQ_MODEL", "openai/gpt-oss-20b"),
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

    def verdict(self, index, *, semantic=True, documentary=True, scope=True):
        return {"index": index, "semantic_relevance": semantic,
                "documentary_support": documentary, "pedagogical_scope": scope}

    def review(self, *verdicts, supported=True):
        return {"objective_supported": supported, "question_reviews": list(verdicts)}

    async def create(self):
        return await lab.create("developer.lumia", self.subject, self.objective, "live")

    async def assert_abstention(self, code):
        with self.assertRaises(HTTPException) as ctx:
            await self.create()
        self.assertEqual(ctx.exception.status_code, 422)
        self.assertEqual(ctx.exception.detail["code"], code)
        self.assertFalse(self.db.exists(), "Abstention must not create a lab session")

    async def test_trace_distinguishes_review_variation_without_exposing_text(self):
        self.semantic_hits = [self.hit(self.cross)]
        prompt = "Qual é a definição de produto vetorial?"
        generation = {"questions": [self.question(prompt, self.cross)]}
        self.responses = [generation, self.review(self.verdict(1), supported=False),
                          generation, self.review(self.verdict(1))]
        with self.assertLogs(lab.logger, level="INFO") as captured:
            await self.assert_abstention("objective_unsupported")
            await self.create()
        traces = [line for line in captured.output if "Dev lab trace=" in line]
        logs = "\n".join(traces)
        for private in (self.subject, self.objective, self.cross, prompt, "VET-ebook.pdf"):
            self.assertNotIn(private, logs)
        for value in ("reason=review_objective_unsupported", "status=422",
                      "objective_supported=False", "objective_supported=True",
                      "event=created", "documentary_support=True", "passage_id="):
            self.assertIn(value, logs)
        reviews = [line for line in traces if "stage=ObjectiveReview" in line]
        self.assertEqual(len(reviews), 2)
        self.assertEqual(reviews[0].split("input_id=")[1], reviews[1].split("input_id=")[1])
        self.assertEqual(len({line.split("trace=")[1].split()[0] for line in traces}), 2)
        self.assertEqual(lab._trace_id.get(), "-")

    async def test_trace_distinguishes_early_rejection_reasons(self):
        with self.assertLogs(lab.logger, level="INFO") as captured:
            await self.assert_abstention("objective_unsupported")
            self.semantic_hits = [self.hit(self.cross)]
            self.responses = [{"questions": []}, {"questions": [self.question("Q?", "invented")]}]
            await self.assert_abstention("objective_unsupported")
            await self.assert_abstention("objective_unverified")
        logs = "\n".join(captured.output)
        for reason in ("empty_retrieval", "no_generated_questions", "no_verified_quotes"):
            self.assertIn("reason=" + reason, logs)

    async def test_empty_retrieval_abstains_without_question_generation(self):
        await self.assert_abstention("objective_unsupported")
        self.assertEqual(self.calls, [])
        self.assertEqual(len(self.plan_calls), 1)

    async def test_generation_abstains_for_unrelated_material(self):
        self.semantic_hits = [self.hit(self.generic)]
        self.responses = [{"questions": []}]
        await self.assert_abstention("objective_unsupported")
        self.assertEqual(len(self.calls), 1)

    async def test_review_rejects_screenshot_style_adjacent_question(self):
        self.semantic_hits = [self.hit(self.generic)]
        self.responses = [
            {"questions": [self.question("Qual é a norma de um vetor unitário?", self.generic)]},
            self.review(self.verdict(1, semantic=False, scope=False), supported=False),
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
            self.review(self.verdict(1), self.verdict(2, semantic=False, scope=False)),
        ]
        session = await self.create()
        self.assertEqual(len(session["questions"]), 1)
        self.assertEqual(session["questions"][0]["grounding_quote"], self.cross)
        self.assertEqual(self.calls[0]["sources"], [
            {"source": "VET-ebook.pdf", "text": self.cross},
            {"source": "VET-ebook.pdf", "text": self.generic},
        ])
        self.assertEqual(len(self.calls[1]["questions"]), 2)
        self.assertEqual(session["protocol"], "experimental-v4")
        self.assertEqual(set(self.calls[1]["questions"][0]),
                         {"index", "question", "source_index", "grounding_quote"})
        self.assertTrue(self.db.exists())

    async def test_supported_objective_with_no_aligned_questions_abstains(self):
        self.semantic_hits = [self.hit(self.cross)]
        self.responses = [
            {"questions": [self.question("Qual é a norma de um vetor unitário?", self.cross)]},
            self.review(self.verdict(1, semantic=False, documentary=False, scope=False)),
        ]
        await self.assert_abstention("objective_unverified")

    async def test_java_function_equivalence_retrieves_definition_beyond_first_2000_chars(self):
        self.subject = "PROGRAMACAO_ORIENTADA_A_OBJETOS"
        self.directory = self.root / "shared" / self.subject
        self.directory.mkdir(parents=True)
        (self.directory / "POO.pdf").write_bytes(b"test material")
        self.source = f"{self.subject}/POO.pdf"
        self.objective = "Entender o que é uma função"
        self.plan_terms = ["método", "métodos", "função"]
        definition = "Métodos Java executam operações definidas em uma classe e podem receber parâmetros."
        self.chunks = [self.hit(("Conteúdo introdutório sem relação. " * 150) + definition)]
        self.semantic_hits = [self.hit(self.generic)]
        self.responses = [
            {"questions": [self.question("Como um método em Java representa a operação solicitada?", definition)]},
            self.review(self.verdict(1)),
        ]
        session = await self.create()
        self.assertEqual(session["objective"], self.objective)
        self.assertIn("método", session["objective_search_terms"])
        self.assertIn("método", self.searched_queries[0])
        self.assertIn(definition, self.calls[0]["sources"][0]["text"])
        self.assertEqual(len(session["questions"]), 1)
        self.assertEqual(self.calls[1]["subject"], self.subject)

    async def test_each_failed_dimension_blocks_a_candidate_even_with_literal_quote(self):
        self.semantic_hits = [self.hit(self.cross)]
        candidates = [self.question(text, self.cross) for text in (
            "A pergunta aprovada", "A pergunta fora do tema", "A pergunta sem suporte substantivo",
            "A pergunta fora do escopo pedagógico",
        )]
        self.responses = [
            {"questions": candidates},
            self.review(self.verdict(4, scope=False), self.verdict(2, semantic=False),
                        self.verdict(1), self.verdict(3, documentary=False)),
        ]
        session = await self.create()
        self.assertEqual([q["question"] for q in session["questions"]], [candidates[0]["question"]])

    async def test_scope_rejection_alone_preserves_objective_supported_abstention(self):
        self.semantic_hits = [self.hit(self.cross)]
        self.responses = [
            {"questions": [self.question("Compare o produto vetorial com o escalar.", self.cross)]},
            self.review(self.verdict(1, scope=False)),
        ]
        await self.assert_abstention("objective_unverified")

    async def test_invalid_review_coverage_is_technical_failure_not_abstention(self):
        self.semantic_hits = [self.hit(self.cross)]
        candidates = [self.question(text, self.cross) for text in ("Questão A", "Questão B")]
        for verdicts in [(self.verdict(1),), (self.verdict(1), self.verdict(1)),
                         (self.verdict(1), self.verdict(3))]:
            with self.subTest(verdicts=verdicts):
                self.responses = [{"questions": candidates}, self.review(*verdicts)]
                with self.assertRaises(HTTPException) as ctx:
                    await self.create()
                self.assertEqual(ctx.exception.status_code, 502)
                self.assertFalse(self.db.exists())

    def test_single_concept_accented_and_unaccented_search_are_equivalent(self):
        chunks = [self.hit("A função recebe um argumento.")]
        left = lab._objective_lexical_hits("entender o que é uma função", chunks, {self.source})
        right = lab._objective_lexical_hits("entender o que é uma funcao", chunks, {self.source})
        self.assertEqual(left, right)
        self.assertEqual(len(left), 1)


if __name__ == "__main__":
    unittest.main()
