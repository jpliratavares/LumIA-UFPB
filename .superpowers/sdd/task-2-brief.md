### Task 2: DOK Classifier and Prompt Modules

**Files:**
- Create: `apps/api/app/prompts/__init__.py`
- Create: `apps/api/app/prompts/dok.py`
- Create: `apps/api/app/prompts/educational_answer.py`
- Create: `apps/api/app/prompts/analytics.py`
- Create: `apps/api/app/prompts/cognitive_progression.py`
- Create: `apps/api/app/services/dok_service.py`
- Create: `apps/api/test_dok_service.py`
- Modify: `apps/api/app/services/llm_service.py`

**Interfaces:**
- Produces: `DOKClassification(level: int, confidence: float, rationale: str, source: str)`
- Produces: `classify_dok(question: str, subject: str | None = None, client=None) -> DOKClassification`
- Consumes: `llm_service._call_groq`, `llm_service._get_groq_client`, `GROQ_API_KEY`

- [ ] **Step 1: Write failing DOK fallback tests**

Create `apps/api/test_dok_service.py`:

```python
import asyncio

from app.services.dok_service import classify_dok


def classify(text):
    return asyncio.run(classify_dok(text, subject="CALCULO_I"))


def test_dok_level_1_for_recall_definition(monkeypatch):
    monkeypatch.setattr("app.services.dok_service.GROQ_API_KEY", None)
    result = classify("O que e uma derivada?")
    assert result.level == 1
    assert 0.0 <= result.confidence <= 1.0
    assert result.source == "heuristic"


def test_dok_level_2_for_explain_compare(monkeypatch):
    monkeypatch.setattr("app.services.dok_service.GROQ_API_KEY", None)
    assert classify("Explique a diferenca entre limite e derivada").level == 2


def test_dok_level_3_for_justify_analyze(monkeypatch):
    monkeypatch.setattr("app.services.dok_service.GROQ_API_KEY", None)
    assert classify("Justifique por que esta funcao nao e continua").level == 3


def test_dok_level_4_for_design_investigation(monkeypatch):
    monkeypatch.setattr("app.services.dok_service.GROQ_API_KEY", None)
    assert classify("Crie uma investigacao comparando tres metodos numericos").level == 4
```

- [ ] **Step 2: Run tests and verify RED**

Run: `python -m pytest apps/api/test_dok_service.py -q`

Expected: FAIL with missing module.

- [ ] **Step 3: Implement prompt modules and heuristic DOK classifier**

Add `apps/api/app/prompts/dok.py` with `build_dok_messages(question, subject)` returning system/user messages and JSON contract. Add prompt modules for educational answer, analytics, and cognitive progression by moving existing literal prompt text into named helpers/constants.

Implement `dok_service.py` with local normalization and rule ordering DOK 4, then 3, then 2, then 1, defaulting to level 2 at confidence `0.45`.

- [ ] **Step 4: Run DOK tests and verify GREEN**

Run: `python -m pytest apps/api/test_dok_service.py -q`

Expected: PASS.

- [ ] **Step 5: Write failing Groq JSON parsing test**

Append:

```python
class FakeClient:
    pass


def test_dok_uses_groq_json_when_available(monkeypatch):
    async def fake_call(client, messages, temperature=0.1, max_tokens=120):
        return '{"level": 3, "confidence": 0.91, "rationale": "analise"}'

    monkeypatch.setattr("app.services.dok_service.GROQ_API_KEY", "key")
    monkeypatch.setattr("app.services.dok_service._get_groq_client", lambda: FakeClient())
    monkeypatch.setattr("app.services.dok_service._call_groq", fake_call)

    result = asyncio.run(classify_dok("Analise o grafico"))

    assert result.level == 3
    assert result.confidence == 0.91
    assert result.source == "groq"
```

- [ ] **Step 6: Run test and verify RED**

Run: `python -m pytest apps/api/test_dok_service.py::test_dok_uses_groq_json_when_available -q`

Expected: FAIL because Groq path is not implemented.

- [ ] **Step 7: Implement Groq path and prompt extraction in `llm_service.py`**

Implement Groq JSON parsing in `classify_dok()`, with fallback to heuristic on any exception. Refactor `llm_service.py` to import prompt helpers from `app.prompts.educational_answer` and `app.prompts.analytics` while preserving function signatures and outputs.

- [ ] **Step 8: Run focused tests**

Run:

```bash
python -m pytest apps/api/test_dok_service.py apps/api/test_llm_groq_retry.py apps/api/test_analytics_categorization.py -q
```

Expected: PASS.

- [ ] **Step 9: Commit**

Run:

```bash
git add apps/api/app/prompts apps/api/app/services/dok_service.py apps/api/app/services/llm_service.py apps/api/test_dok_service.py
git commit -m "feat: add dok classifier and prompt modules"
```


