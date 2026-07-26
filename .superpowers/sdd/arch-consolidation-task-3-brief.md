### Task 3: DOK Provenance and Conservative Fallback

**Files:**
- Modify: `apps/api/app/services/dok_service.py`
- Modify: `apps/api/app/prompts/dok.py`
- Modify: `apps/api/app/services/learning_store.py`
- Modify: `apps/api/test_dok_service.py`
- Modify: `apps/api/test_learning_store.py`

**Interfaces:**
- Extends `DOKClassification`:

```python
class DOKClassification:
    level: int
    confidence: float
    rationale: str
    source: str
    methodology_version: str
    prompt_version: str | None
    classifier_model: str | None
```

- Extends `save_student_interaction(...)` with optional keyword-only fields:

```python
dok_source: str | None = None
dok_methodology_version: str | None = None
dok_prompt_version: str | None = None
dok_classifier_model: str | None = None
dok_rationale: str | None = None
```

- [ ] **Step 1: Write failing DOK provenance tests**

Add to `apps/api/test_dok_service.py`:

```python
def test_dok_result_contains_methodology_prompt_and_model_for_groq(monkeypatch):
    async def fake_call(client, messages, temperature=0.1, max_tokens=120):
        return '{"level": 3, "confidence": 0.91, "rationale": "analise"}'

    monkeypatch.setattr("app.services.dok_service.GROQ_API_KEY", "key")
    monkeypatch.setattr("app.services.dok_service.GROQ_MODEL", "llama-test")
    monkeypatch.setattr("app.services.dok_service._get_groq_client", lambda: object())
    monkeypatch.setattr("app.services.dok_service._call_groq", fake_call)

    result = asyncio.run(classify_dok("Analise o grafico"))

    assert result.source == "groq"
    assert result.methodology_version == "webb_dok_cognitive_load_v1"
    assert result.prompt_version == "dok_prompt_v1"
    assert result.classifier_model == "llama-test"
    assert result.rationale == "analise"
```

Add fallback tests:

```python
def test_fallback_never_returns_dok_4(monkeypatch):
    monkeypatch.setattr("app.services.dok_service.GROQ_API_KEY", None)

    result = classify("Desenvolva um projeto de investigacao ao longo do semestre comparando tres metodos.")

    assert result.level == 2
    assert result.confidence == 0.35
    assert result.source == "heuristic"
    assert result.prompt_version is None
    assert result.classifier_model is None
```

Add store round-trip:

```python
def test_student_interaction_round_trips_dok_provenance(tmp_path):
    learning_store.init_learning_store(tmp_path / "learning.sqlite3")
    student = learning_store.upsert_student("alice", "alice.sigaa", "Alice", "student", [])

    row = learning_store.save_student_interaction(
        student_id="alice",
        profile_id=student["profile_id"],
        chat_id="chat-1",
        question="Question",
        answer="Answer",
        dok_level=2,
        dok_confidence=0.35,
        dok_source="heuristic",
        dok_methodology_version="webb_dok_cognitive_load_v1",
        dok_prompt_version=None,
        dok_classifier_model=None,
        dok_rationale="fallback uncertainty",
        theme=None,
        subject="CALCULO_I",
        model="answer-model",
        lumia_version="test-version",
        trace_id="trace-1",
    )

    assert row["dok_source"] == "heuristic"
    assert row["dok_methodology_version"] == "webb_dok_cognitive_load_v1"
    assert row["dok_rationale"] == "fallback uncertainty"
```

- [ ] **Step 2: Run RED**

```bash
python -m pytest apps/api/test_dok_service.py apps/api/test_learning_store.py::test_student_interaction_round_trips_dok_provenance -q
```

Expected: FAIL because metadata fields and no-DOK-4 fallback are not implemented.

- [ ] **Step 3: Implement DOK provenance**

In `dok_service.py`:

- import `GROQ_MODEL`;
- add constants `DOK_METHODOLOGY_VERSION` and `DOK_PROMPT_VERSION`;
- extend `DOKClassification`;
- return metadata from both Groq and fallback;
- change fallback to return only DOK 1 or DOK 2.

In `prompts/dok.py`:

- add `DOK_PROMPT_VERSION = "dok_prompt_v1"`;
- include the prompt version in the system message.

In `learning_store.py`:

- accept provenance fields in `save_student_interaction`;
- default missing values to legacy-safe values only for compatibility tests;
- persist values into V3 columns.

- [ ] **Step 4: Run GREEN**

```bash
python -m pytest apps/api/test_dok_service.py apps/api/test_learning_store.py -q
```

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add apps/api/app/services/dok_service.py apps/api/app/prompts/dok.py apps/api/app/services/learning_store.py apps/api/test_dok_service.py apps/api/test_learning_store.py
git commit -m "feat: persist dok scientific provenance"
```

---

