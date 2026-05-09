import unittest

from app.services.analytics_service import categorize_question


class TestAnalyticsCategorization(unittest.TestCase):

    def test_definition_intent(self):
        self.assertEqual(categorize_question("o que é uma derivada?"), "definicao")
        self.assertEqual(categorize_question("oii o que sao derivadas"), "definicao")

    def test_concept_intent(self):
        self.assertEqual(categorize_question("Pode me explicar derivadas?"), "conceito")

    def test_math_calculation_intent(self):
        self.assertEqual(categorize_question("como calculo limites?"), "calculo")

    def test_examples_intent(self):
        self.assertEqual(categorize_question("me da um exemplo de derivada"), "exemplos")

    def test_exercise_intent(self):
        self.assertEqual(categorize_question("resolva a questao de limite"), "exercicio")
        self.assertEqual(categorize_question("como resolver derivadas passo a passo"), "exercicio")

    def test_theory_intent(self):
        self.assertEqual(categorize_question("demonstre o teorema fundamental do calculo"), "teoria")

    def test_context_helps_short_question(self):
        self.assertEqual(
            categorize_question("E, derivadas?", topic="Calculo de Derivadas"),
            "calculo",
        )

    def test_detailed_doubts_current_assignments(self):
        self.assertEqual(categorize_question("o que e uma derivada"), "definicao")
        self.assertEqual(categorize_question("O que sao derivadas?"), "definicao")
        self.assertEqual(categorize_question("oii o que sao derivadas"), "definicao")
        self.assertEqual(categorize_question("O que e calculo? E derivadas?"), "definicao")
        self.assertEqual(categorize_question("Pode me explicar derivadas?"), "conceito")

    def test_explicit_intent_overrides_topic_bias(self):
        self.assertEqual(categorize_question("o que é uma derivada", topic="Derivadas"), "definicao")
        self.assertEqual(categorize_question("O que são derivadas?", topic="Derivadas"), "definicao")
        self.assertEqual(categorize_question("oii o que sao derivadas", topic="Derivadas"), "definicao")
        self.assertEqual(categorize_question("O que e calculo? E derivadas?", topic="Cálculo"), "definicao")
        self.assertEqual(categorize_question("Pode me explicar derivadas?", topic="Derivadas"), "conceito")


if __name__ == "__main__":
    unittest.main()
