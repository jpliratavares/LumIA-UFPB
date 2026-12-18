"""Bilingual lab integration with controlled provider output; no external calls."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

from app.services import dev_lab_service as lab


class LabLanguageTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name)
        for name, value in [("DATA_DIR", root), ("DB_PATH", root / "sessions.sqlite3")]:
            patcher = patch.object(lab, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    async def test_demo_switch_preserves_existing_messages_and_literal_evidence(self):
        s = await lab.create("developer", lab.DEMO, "", "demo", language="en")
        self.assertEqual(s["language"], "en")
        self.assertIn("dot product", s["questions"][0]["question"])
        self.assertEqual(s["questions"][0]["source_excerpt"], lab.DEMO_MATERIAL_EN)
        s = await lab.select("developer", s["id"], s["questions"][0]["id"])
        self.assertIn("dot product", s["messages"][-1]["content"])
        original = s["messages"].copy()
        quote = "The dot product is always zero."
        s = await lab.message("developer", s["id"], quote, language="pt-BR")
        self.assertEqual(s["language"], "pt-BR")
        self.assertEqual(s["messages"][:len(original)], original)
        self.assertEqual(s["evidence"][0]["quote"], quote)
        self.assertIn("correção", s["evidence"][0]["observation"])
        s = await lab.message("developer", s["id"], "If the vectors are orthogonal, the cosine of 90 degrees is zero.", language="en")
        self.assertIn("Closure simulation", s["messages"][-1]["content"])
        self.assertIn("geometric explanation", s["evidence"][-1]["observation"])
        self.assertTrue(s["resolution_open"])
        self.assertEqual(lab.get("developer", s["id"]), s)

    async def test_portuguese_default_and_legacy_session(self):
        s = await lab.create("developer", lab.DEMO, "", "demo")
        self.assertEqual(s["language"], "pt-BR")
        self.assertIn("produto escalar", s["questions"][0]["question"])
        s.pop("language")
        with lab.db() as conn:
            conn.execute("UPDATE sessions SET payload=? WHERE id=?", (json.dumps(s), s["id"]))
        self.assertEqual(lab.get("developer", s["id"])["language"], "pt-BR")
        s = await lab.select("developer", s["id"], s["questions"][0]["id"], language="en")
        self.assertIn("dot product", s["messages"][-1]["content"])
        self.assertIn("produto escalar", s["messages"][0]["content"])

    async def test_live_language_propagates_without_translating_documentary_evidence(self):
        subject = "CALCULO_VETORIAL"
        objective = "Understand the dot product"
        passage = "O produto escalar é a soma dos produtos das componentes correspondentes."
        sources = [{"source": "vetores.pdf", "text": passage}]
        quote = "O produto escalar é uma soma."
        calls = []

        async def structured(system, payload, schema):
            calls.append((schema, system, payload))
            if schema is lab.ObjectiveSearchPlan:
                return lab.ObjectiveSearchPlan(terms=["produto escalar"])
            if schema is lab.Generation:
                return lab.Generation(questions=[lab.Candidate(
                    question="What is the dot product?", objective=objective,
                    source_index=1, grounding_quote=passage, rationale="Definition.", intended_dok=1)])
            if schema is lab.ObjectiveReview:
                return lab.ObjectiveReview(objective_supported=True, question_reviews=[
                    lab.QuestionReview(index=1, semantic_relevance=True, documentary_support=True, pedagogical_scope=True)])
            if "student_message" in payload:
                return lab.Turn(answer="Isso mesmo.", evidence=[
                    lab.Evidence(kind="reach", quote=quote, observation="Definição parcial.")])
            return lab.Turn(answer="Try explaining the dot product.")

        retrieve = AsyncMock(return_value=sources)
        with patch.object(lab, "_scope"), patch.object(lab, "_sources", retrieve), patch.object(lab, "_structured", structured):
            s = await lab.create("developer", subject, objective, "live", language="en")
            self.assertEqual(s["objective"], objective)
            self.assertEqual(s["questions"][0]["grounding_quote"], passage)
            self.assertEqual(s["questions"][0]["source"], "vetores.pdf")
            self.assertEqual(s["questions"][0]["source_excerpt"], passage)
            self.assertEqual(retrieve.await_args.kwargs["search_terms"], ["produto escalar"])
            self.assertIn("equivalentes em português", calls[0][1])
            self.assertIn("in English", calls[1][1])
            self.assertEqual(calls[2][0], lab.ObjectiveReview)
            self.assertEqual(calls[2][2]["objective"], objective)
            self.assertEqual(calls[2][2]["sources"], sources)
            self.assertNotIn("language", calls[2][2])
            s = await lab.select("developer", s["id"], s["questions"][0]["id"], language="en")
            self.assertIn("in English", calls[3][1])
            self.assertIn(passage, retrieve.await_args.args[1])
            s = await lab.message("developer", s["id"], quote, language="pt-BR")
            self.assertIn("português brasileiro", calls[4][1])
            self.assertEqual(s["messages"][-1]["content"], "Isso mesmo.")
            self.assertEqual(s["evidence"][0]["quote"], quote)
            self.assertEqual(len(calls), 5, "Language selection adds no inference stage")


if __name__ == "__main__":
    unittest.main()
