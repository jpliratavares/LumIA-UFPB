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

    def test_quick_mode_has_local_identity_fallback_without_groq(self):
        original_key = llm_service.GROQ_API_KEY

        try:
            llm_service.GROQ_API_KEY = None
            answer, log_message, model = asyncio.run(
                llm_service.answer_with_groq(
                    "Quem é você?",
                    [],
                    [],
                    quick_mode=True,
                    subject="ARQUITETURA_DE_COMPUTADORES_I",
                )
            )

            self.assertIn("LumIA", answer)
            self.assertIn("Arquitetura de Computadores I", answer)
            self.assertNotIn("informacoes suficientes", answer.lower())
            self.assertIsNone(log_message)
            self.assertEqual(model, "FAISS")
        finally:
            llm_service.GROQ_API_KEY = original_key

    def test_identity_fallback_does_not_call_groq_when_key_exists(self):
        original_key = llm_service.GROQ_API_KEY

        try:
            llm_service.GROQ_API_KEY = "fake-key"
            answer, log_message, model = asyncio.run(
                llm_service.answer_with_groq(
                    "O que sabe?",
                    [],
                    [],
                    quick_mode=True,
                    subject="ARQUITETURA_DE_COMPUTADORES_I",
                )
            )

            self.assertIn("Arquitetura de Computadores I", answer)
            self.assertIn("materiais disponíveis", answer)
            self.assertIsNone(log_message)
            self.assertEqual(model, "FAISS")
        finally:
            llm_service.GROQ_API_KEY = original_key


if __name__ == "__main__":
    unittest.main()
