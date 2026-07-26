### Task 1: Conservative DOK Fallback and Prompt Contract

**Files:**
- Modify: `apps/api/app/services/dok_service.py`
- Modify: `apps/api/app/prompts/dok.py`
- Modify: `apps/api/test_dok_service.py`

**Interfaces:**
- Preserves: `classify_dok(question: str, subject: str | None = None, client=None) -> DOKClassification`
- Produces: fallback that only emits confident DOK 1/4 for extremely clear cases and otherwise DOK 2 with low confidence.

- [ ] **Step 1: Write failing fallback tests**

Add tests to `apps/api/test_dok_service.py`:

```python
def test_fallback_does_not_promote_justification_keyword_to_dok_3(monkeypatch):
    monkeypatch.setattr("app.services.dok_service.GROQ_API_KEY", None)

    result = classify("Justifique sua resposta sobre limites.")

    assert result.level == 2
    assert result.confidence <= 0.5
    assert result.source == "heuristic"


def test_fallback_marks_direct_recall_as_dok_1_with_moderate_confidence(monkeypatch):
    monkeypatch.setattr("app.services.dok_service.GROQ_API_KEY", None)

    result = classify("O que e uma derivada?")

    assert result.level == 1
    assert 0.5 <= result.confidence <= 0.7
    assert result.source == "heuristic"


def test_fallback_marks_explicit_extended_investigation_as_dok_4(monkeypatch):
    monkeypatch.setattr("app.services.dok_service.GROQ_API_KEY", None)

    result = classify("Desenvolva um projeto de investigacao ao longo do semestre comparando tres metodos numericos.")

    assert result.level == 4
    assert 0.5 <= result.confidence <= 0.7
    assert result.source == "heuristic"
```

- [ ] **Step 2: Run RED**

Run: `python -m pytest apps/api/test_dok_service.py -q`

Expected: FAIL because current fallback maps `justifique` to DOK 3 and uses high `0.8` confidence.

- [ ] **Step 3: Implement conservative fallback**

Update `_heuristic_classify()`:

- DOK 1 only for normalized patterns such as `o que e`, `o que sao`, `defina`, `liste`, `identifique`.
- DOK 4 only when a long-horizon marker such as `projeto`, `investigacao`, `ao longo`, `planeje`, or `desenvolva` appears with at least one extended-work marker such as `semestre`, `varias etapas`, `comparando tres`, `pesquisa`, `plano`.
- Everything else returns DOK 2, confidence `0.35`, rationale stating fallback uncertainty.
- DOK 1/4 fallback confidence should be `0.6`.

Update `apps/api/app/prompts/dok.py` so the system prompt instructs the LLM to classify by cognitive load dimensions from the spec and to ignore keyword-only shortcuts.

- [ ] **Step 4: Run GREEN**

Run: `python -m pytest apps/api/test_dok_service.py -q`

Expected: PASS.

- [ ] **Step 5: Commit**

Run:

```bash
git add apps/api/app/services/dok_service.py apps/api/app/prompts/dok.py apps/api/test_dok_service.py
git commit -m "fix: make dok fallback conservative"
```


