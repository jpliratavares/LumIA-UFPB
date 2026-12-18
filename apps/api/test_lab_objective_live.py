"""Opt-in live regression of pedagogical scope; no corpus or session writes.

The source is a synthetic, controlled passage that supports both questions.
This isolates objective alignment from retrieval and document coverage. The
expected decisions are human-labelled, not supplied by a mocked reviewer.
"""
import os
import unittest

from app.services import dev_lab_service as lab


SUBJECT = "PROGRAMACAO_ORIENTADA_A_OBJETOS"
INTRO_OBJECTIVE = "Entender o que é uma função."
RELATION_OBJECTIVE = "Entender o que é um método em POO e sua relação com o conceito de função."
DIRECT_QUESTION = "O que é uma função em programação?"
# Observed suggestion, reproduced verbatim from the live developer lab.
OBSERVED_QUESTION = (
    "O que é um método em programação orientada a objetos e como ele se relaciona "
    "com a definição de função no contexto de POO?"
)
PASSAGE = (
    "Em programação, uma função é um bloco reutilizável de instruções que realiza uma tarefa. "
    "Em Java, as operações desse tipo são declaradas como métodos de uma classe. "
    "Um método é uma função associada a uma classe ou a um objeto. "
    "Métodos podem receber argumentos e devolver resultados."
)
SOURCES = [{"source": "fixture-escopo-pedagogico.txt", "text": PASSAGE}]


def candidate(question, objective, dok):
    return lab.Candidate(question=question, objective=objective, intended_dok=dok,
                         source_index=1, grounding_quote=PASSAGE)


@unittest.skipUnless(os.getenv("LUMIA_RUN_LIVE_GROQ_TEST", "").lower() in {"1", "true", "yes"},
                     "Set LUMIA_RUN_LIVE_GROQ_TEST=1 to run the real model.")
@unittest.skipUnless(lab.llm_service.GROQ_API_KEY, "GROQ_API_KEY is required.")
class LivePedagogicalScopeRegression(unittest.IsolatedAsyncioTestCase):
    async def test_introductory_objective_accepts_definition_but_rejects_extra_comparison(self):
        offered = await lab._review_objective_questions(
            SUBJECT, INTRO_OBJECTIVE, SOURCES,
            [candidate(DIRECT_QUESTION, INTRO_OBJECTIVE, 1),
             candidate(OBSERVED_QUESTION, INTRO_OBJECTIVE, 2)],
        )
        self.assertEqual(
            [question.question for question in offered], [DIRECT_QUESTION],
            "Scope drift: the direct question must pass, while the observed compound question must not. "
            "Both are supported in the fixture; document support alone is insufficient.",
        )

    async def test_same_comparison_passes_when_explicitly_requested(self):
        offered = await lab._review_objective_questions(
            SUBJECT, RELATION_OBJECTIVE, SOURCES,
            [candidate(OBSERVED_QUESTION, RELATION_OBJECTIVE, 2)],
        )
        self.assertEqual([question.question for question in offered], [OBSERVED_QUESTION],
                         "The same question is valid when the expanded objective expressly requests it.")


if __name__ == "__main__":
    unittest.main()
