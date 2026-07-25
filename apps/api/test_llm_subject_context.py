import asyncio
import unittest

from app.services import llm_service
from app.services.llm_service import build_groq_prompt


class TestLlmSubjectContext(unittest.TestCase):
    def test_rag_prompt_includes_selected_subject(self):
        messages = build_groq_prompt(
            "consegue me explicar limites?",
            [{"source": "CALCULO_I/Calc.pdf", "text": "Limites descrevem o comportamento de funcoes."}],
            [],
            subject="CALCULO_I",
        )

        system = messages[0]["content"]
        user = messages[1]["content"]

        self.assertIn("Disciplina selecionada: CALCULO I", user)
        self.assertIn("disciplina: CALCULO I", system)
        self.assertIn("nao pergunte qual e a area ou disciplina", system)

    def test_quick_prompt_also_includes_selected_subject(self):
        messages = build_groq_prompt("oi", [], [], quick_mode=True, subject="CALCULO_I")

        self.assertIn("Disciplina selecionada: CALCULO I", messages[1]["content"])
        self.assertIn("disciplina: CALCULO I", messages[0]["content"])

    def test_prompt_keeps_more_than_four_history_messages(self):
        history = [
            {"role": "user", "content": f"mensagem antiga {i}"}
            for i in range(8)
        ]

        messages = build_groq_prompt("continua?", [], history, quick_mode=True, subject="CALCULO_I")
        user = messages[1]["content"]

        self.assertIn("mensagem antiga 0", user)
        self.assertIn("mensagem antiga 7", user)

    def test_identity_question_is_classified_as_quick_without_groq(self):
        original_key = llm_service.GROQ_API_KEY

        try:
            llm_service.GROQ_API_KEY = None
            prompt_type, query = asyncio.run(
                llm_service.classify_prompt("Quem é você?", subject="ARQUITETURA_DE_COMPUTADORES_I")
            )

            self.assertEqual(prompt_type, "quick")
            self.assertEqual(query, "Quem é você?")
        finally:
            llm_service.GROQ_API_KEY = original_key

    def test_quick_mode_returns_groq_error_without_key(self):
        original_key = llm_service.GROQ_API_KEY

        try:
            llm_service.GROQ_API_KEY = None
            answer, log_message, model = asyncio.run(
                llm_service.answer_with_groq(
                    "Quem e voce?",
                    [],
                    [],
                    quick_mode=True,
                    subject="ARQUITETURA_DE_COMPUTADORES_I",
                )
            )

            self.assertIn("Groq", answer)
            self.assertIn("GROQ_API_KEY", answer)
            self.assertIsNotNone(log_message)
            self.assertEqual(model, "GROQ_ERROR")
        finally:
            llm_service.GROQ_API_KEY = original_key

    def test_quick_mode_reports_groq_failure_when_key_is_invalid(self):
        original_key = llm_service.GROQ_API_KEY
        original_call_groq = llm_service._call_groq

        try:
            llm_service.GROQ_API_KEY = "fake-key"

            async def fail_groq(*args, **kwargs):
                raise RuntimeError("Groq unavailable")

            llm_service._call_groq = fail_groq
            answer, log_message, model = asyncio.run(
                llm_service.answer_with_groq(
                    "O que sabe?",
                    [],
                    [],
                    quick_mode=True,
                    subject="ARQUITETURA_DE_COMPUTADORES_I",
                )
            )

            self.assertIn("Groq", answer)
            self.assertIsNotNone(log_message)
            self.assertEqual(model, "GROQ_ERROR")
        finally:
            llm_service.GROQ_API_KEY = original_key
            llm_service._call_groq = original_call_groq

    def test_rag_with_hits_returns_groq_error_when_disabled(self):
        original_key = llm_service.GROQ_API_KEY

        try:
            llm_service.GROQ_API_KEY = None
            answer, log_message, model = asyncio.run(
                llm_service.answer_with_groq(
                    "O que e Python?",
                    [
                        {
                            "source": "Doc Python.txt",
                            "text": "Python e uma linguagem de programacao de alto nivel, interpretada e de sintaxe simples.",
                        }
                    ],
                    [],
                    subject="LINGUAGEM_DE_PROGRAMACAO",
                )
            )

            self.assertIn("Groq", answer)
            self.assertIn("GROQ_API_KEY", answer)
            self.assertNotIn("Doc Python.txt", answer)
            self.assertIsNotNone(log_message)
            self.assertEqual(model, "GROQ_ERROR")
        finally:
            llm_service.GROQ_API_KEY = original_key


if __name__ == "__main__":
    unittest.main()
