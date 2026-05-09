import unittest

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


if __name__ == "__main__":
    unittest.main()
