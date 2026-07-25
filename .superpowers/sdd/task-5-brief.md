### Task 5: Chat Pipeline Persistence and Metrics

**Files:**
- Modify: `apps/api/app/routes/chat.py`
- Modify: `apps/api/app/schemas.py`
- Create: `apps/api/test_chat_learning_pipeline.py`

**Interfaces:**
- Consumes: `classify_dok`
- Consumes: `learning_store.get_student`, `upsert_student`, `save_student_interaction`, `save_student_learning_profile`, `save_pipeline_metrics`, `list_student_interactions`
- Consumes: `analyze_cognitive_progression`, `build_dok_distribution`
- Produces: `MessageResponse` optional fields `dok_level`, `dok_confidence`, `theme`, `trace_id`

- [ ] **Step 1: Write failing service-level chat persistence test**

Create `apps/api/test_chat_learning_pipeline.py` with a lightweight route test using monkeypatches:

```python
from fastapi.testclient import TestClient

from app.main import app
from app.services import learning_store, rag_service


def test_chat_message_persists_dok_interaction_profile_and_metrics(monkeypatch, tmp_path):
    learning_store.init_learning_store(tmp_path / "learning.sqlite3")
    learning_store.upsert_student(
        student_id="alice",
        sigaa_user_id="alice",
        name="Alice",
        role="student",
        subjects=["CALCULO_I"],
    )
    rag_service.DATA_DIR = tmp_path
    rag_service._chats = {}
    rag_service.set_chat("alice", "chat-1", "CALCULO_I", [])

    monkeypatch.setattr("app.routes.chat.check_token_limit", lambda user_id: (True, "ok"))
    monkeypatch.setattr("app.routes.chat.increment_user_usage", lambda user_id: None)
    monkeypatch.setattr("app.routes.chat.list_subjects", lambda user_id: ["CALCULO_I"])

    async def fake_classify_prompt(message, subject=None):
        return "quick", message

    async def fake_answer(question, hits, history, quick_mode=False, subject=None):
        return "Resposta teste", None, "test-model"

    monkeypatch.setattr("app.routes.chat.classify_prompt", fake_classify_prompt)
    monkeypatch.setattr("app.routes.chat.answer_with_groq", fake_answer)

    client = TestClient(app)
    response = client.post(
        "/chat/chat-1/message",
        headers={"X-User-Id": "alice"},
        json={"message": "O que e derivada?"},
    )

    assert response.status_code == 200
    data = response.json()
    assert data["dok_level"] == 1
    assert data["dok_confidence"] > 0
    assert data["trace_id"]

    interactions = learning_store.list_student_interactions("alice")
    assert len(interactions) == 1
    assert interactions[0]["question"] == "O que e derivada?"

    profile = learning_store.get_student_learning_profile("alice")
    assert profile is not None
```

- [ ] **Step 2: Run test and verify RED**

Run: `python -m pytest apps/api/test_chat_learning_pipeline.py -q`

Expected: FAIL because response fields and persistence are missing.

- [ ] **Step 3: Extend schema and chat route**

In `MessageResponse`, add:

```python
dok_level: int | None = None
dok_confidence: float | None = None
theme: str | None = None
trace_id: str | None = None
```

In `send_message`, generate `trace_id = str(uuid.uuid4())`, record timings with `time.perf_counter()`, call `classify_dok`, derive `theme` using `categorize_question` or a short truncation fallback, and persist interaction/profile/metrics after answer generation. On `GROQ_ERROR`, persist pipeline metrics with `status="groq_error"` and return metadata when available.

Create a student lazily if `get_student(user_id)` returns `None`, using `upsert_student(student_id=user_id, sigaa_user_id=user_id, name=user_id, role="student", subjects=list_subjects(user_id))`.

- [ ] **Step 4: Run focused chat pipeline test**

Run: `python -m pytest apps/api/test_chat_learning_pipeline.py -q`

Expected: PASS.

- [ ] **Step 5: Run related backend tests**

Run:

```bash
python -m pytest apps/api/test_chat_persistence.py apps/api/test_learning_store.py apps/api/test_dok_service.py apps/api/test_cognitive_progression_service.py apps/api/test_chat_learning_pipeline.py -q
```

Expected: PASS.

- [ ] **Step 6: Commit**

Run:

```bash
git add apps/api/app/routes/chat.py apps/api/app/schemas.py apps/api/test_chat_learning_pipeline.py
git commit -m "feat: persist chat dok learning pipeline"
```


