import unittest
import unicodedata
from unittest.mock import patch

from app.services.innovation_service import build_subject_innovation_suggestions


def _without_accents(text):
    normalized = unicodedata.normalize("NFD", text)
    return "".join(ch for ch in normalized if unicodedata.category(ch) != "Mn")


def _assert_contains_text(testcase, expected, actual):
    testcase.assertIn(_without_accents(expected).lower(), _without_accents(actual).lower())


def _single_suggestion(question, *, topic="Derivadas", count=3, category="conceito", total=20):
    analytics = {
        "total_questions": total,
        "period_days": 30,
        "top_questions": [
            {
                "question": question,
                "topic": topic,
                "count": count,
                "category": category,
                "sample_answer": "",
            }
        ],
    }
    with patch("app.services.innovation_service._latest_decision_map", return_value={}):
        result = build_subject_innovation_suggestions(
            user_id="prof",
            subject="CALCULO_I",
            analytics=analytics,
            files=[],
        )
    return result["suggestions"][0]


class TestInnovationInterventions(unittest.TestCase):
    def test_conceptual_simple_uses_active_learning(self):
        suggestion = _single_suggestion("O que e uma derivada?", count=3, category="definicao", total=100)
        _assert_contains_text(self, "Duvida conceitual simples", suggestion["title"])
        self.assertIn("aprendizagem ativa", suggestion["prompt"])
        self.assertIn("Freeman et al.", suggestion["reason"])

    def test_partial_understanding_uses_peer_instruction(self):
        suggestion = _single_suggestion("Eu acho que entendi, mas nao sei explicar")
        _assert_contains_text(self, "compreensao parcial", suggestion["title"])
        self.assertIn("Peer Instruction", suggestion["prompt"])
        self.assertIn("resposta individual", suggestion["prompt"])

    def test_collective_recurrence_uses_data_guided_class_intervention(self):
        suggestion = _single_suggestion("Por que isso acontece?", count=12, total=40)
        self.assertIn("recorrente na turma", suggestion["title"])
        _assert_contains_text(self, "mini revisao", suggestion["prompt"])
        self.assertIn("recorrencia coletiva", suggestion["reason"])

    def test_procedural_question_uses_guided_practice(self):
        suggestion = _single_suggestion(
            "Como resolver essa questao passo a passo?",
            category="exercicio",
        )
        self.assertIn("procedimental", suggestion["title"])
        _assert_contains_text(self, "pratica guiada", suggestion["prompt"])
        self.assertIn("Forca da evidencia: media", suggestion["reason"])

    def test_prerequisite_gap_uses_diagnostic_review(self):
        suggestion = _single_suggestion("Nao lembro do anterior, esse assunto depende de que?")
        self.assertIn("pre-requisito", suggestion["title"])
        self.assertIn("retomada diagnostica", suggestion["prompt"])
        self.assertIn("media/baixa", suggestion["reason"])

    def test_low_signal_can_recommend_brief_closure(self):
        suggestion = _single_suggestion("Tenho uma duvida pontual", count=1, category="outros", total=30)
        self.assertIn("Alta compreensao", suggestion["title"])
        self.assertIn("fechamento conceitual breve", suggestion["prompt"])

    def test_intervention_can_use_article_evidence(self):
        article_docs = [
            {
                "source": "articles/freeman.txt",
                "text": "Freeman active learning science engineering mathematics improves student performance.",
            }
        ]
        analytics = {
            "total_questions": 100,
            "period_days": 30,
            "top_questions": [
                {
                    "question": "O que e uma derivada?",
                    "topic": "Derivadas",
                    "count": 3,
                    "category": "definicao",
                    "sample_answer": "",
                }
            ],
        }
        with patch("app.services.innovation_service._latest_decision_map", return_value={}), patch(
            "app.services.innovation_service.load_article_documents",
            return_value=article_docs,
        ), patch("app.services.innovation_service._article_docs_cache", None):
            result = build_subject_innovation_suggestions(
                user_id="prof",
                subject="CALCULO_I",
                analytics=analytics,
                files=[],
            )

        evidence = result["suggestions"][0]["article_evidence"]
        self.assertEqual(evidence[0]["source"], "articles/freeman.txt")


if __name__ == "__main__":
    unittest.main()
