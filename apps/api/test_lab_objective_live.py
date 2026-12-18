"""Opt-in data-driven regression; cases and expectations are separate from test code."""
import os
import unittest

from app.services import dev_lab_service as lab
from pedagogical_scope_benchmark import DATASETS, close_test_client, evaluate_case, load_dataset


@unittest.skipUnless(os.getenv("LUMIA_RUN_LIVE_GROQ_TEST", "").lower() in {"1", "true", "yes"},
                     "Set LUMIA_RUN_LIVE_GROQ_TEST=1 to run the real model.")
@unittest.skipUnless(lab.llm_service.GROQ_API_KEY, "GROQ_API_KEY is required.")
class LivePedagogicalScopeRegression(unittest.IsolatedAsyncioTestCase):
    async def asyncTearDown(self):
        await close_test_client()


def _make_test(case):
    async def test(self):
        result = await evaluate_case(case)
        self.assertIsNone(result["technical_error"], result)
        self.assertEqual(result["observed_outcome"], result["expected_outcome"], result)
        self.assertEqual(result["observed_ids"], result["expected_ids"], result)
    return test


for _case in load_dataset(DATASETS / "regression.json").cases:
    _name = f"test_{_case.case_id}"
    _test = _make_test(_case)
    _test.__name__ = _name
    setattr(LivePedagogicalScopeRegression, _name, _test)


if __name__ == "__main__":
    unittest.main()
