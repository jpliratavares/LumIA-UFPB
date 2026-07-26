### Task 6: Question Analysis Integration

**Files:**
- Create: `apps/api/app/services/question_analysis_service.py`
- Modify: `apps/api/app/routes/chat.py`
- Modify: `apps/api/test_chat_learning_pipeline.py`
- Create: `apps/api/test_question_analysis_service.py`

**Interfaces:**

```python
@dataclass(frozen=True)
class QuestionAnalysis:
    dok: DOKClassification
    theme: str | None
    prompt_type: str
    expanded_query: str
    semantics: InteractionSemantics
    processing_times: dict[str, float]
    classifier_metadata: dict
    stage_statuses: dict

async def analyze_question(message: str, subject: str | None, history: list[dict]) -> QuestionAnalysis
```

- [ ] **Step 1: Write failing service integration tests**

Create `apps/api/test_question_analysis_service.py`:

```python
import asyncio

from app.services.dok_service import DOKClassification
from app.services.question_analysis_service import analyze_question


def test_question_analysis_returns_dok_semantics_and_stage_metadata(monkeypatch):
    async def fake_dok(message, subject=None):
        return DOKClassification(
            level=1,
            confidence=0.6,
            rationale="recall",
            source="heuristic",
            methodology_version="webb_dok_cognitive_load_v1",
            prompt_version=None,
            classifier_model=None,
        )

    async def fake_prompt(message, subject=None):
        return "quick", message

    monkeypatch.setattr("app.services.question_analysis_service.classify_dok", fake_dok)
    monkeypatch.setattr("app.services.question_analysis_service.classify_prompt", fake_prompt)
    monkeypatch.setattr("app.services.question_analysis_service.categorize_question", lambda message: "Definicao")

    result = asyncio.run(analyze_question("O que e derivada?", "CALCULO_I", []))

    assert result.dok.level == 1
    assert result.semantics.kind == "academic"
    assert result.prompt_type == "quick"
    assert result.classifier_metadata["dok_source"] == "heuristic"
    assert "dok_classification" in result.processing_times
    assert result.stage_statuses["dok_classification"] == "success"
```

- [ ] **Step 2: Run RED**

```bash
python -m pytest apps/api/test_question_analysis_service.py -q
```

Expected: FAIL because the service does not exist.

- [ ] **Step 3: Implement analysis service and route integration**

Create `question_analysis_service.py` and move the route's DOK, theme, prompt classification, and interaction semantics calls into `analyze_question`.

In `chat.py`, replace the local blocks with:

```python
analysis = await analyze_question(body.message, subject, chat["messages"])
dok = analysis.dok
theme = analysis.theme
prompt_tipo = analysis.prompt_type
query_expandida = analysis.expanded_query
processing_times.update(analysis.processing_times)
```

- [ ] **Step 4: Run GREEN**

```bash
python -m pytest apps/api/test_question_analysis_service.py apps/api/test_chat_learning_pipeline.py -q
```

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add apps/api/app/services/question_analysis_service.py apps/api/app/routes/chat.py apps/api/test_question_analysis_service.py apps/api/test_chat_learning_pipeline.py
git commit -m "feat: extract question analysis service"
```

---

