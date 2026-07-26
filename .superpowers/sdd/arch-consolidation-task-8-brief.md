### Task 8: Chat Pipeline Service Extraction

**Files:**
- Create: `apps/api/app/services/chat_pipeline.py`
- Modify: `apps/api/app/routes/chat.py`
- Modify: `apps/api/test_chat_learning_pipeline.py`
- Modify: `apps/api/test_chat_persistence.py`

**Interfaces:**

```python
@dataclass(frozen=True)
class ChatPipelineCommand:
    user_id: str
    chat_id: str
    message: str

async def process_chat_message(command: ChatPipelineCommand) -> dict
```

- [ ] **Step 1: Write failing route-shape regression test**

Add to `apps/api/test_chat_learning_pipeline.py`:

```python
def test_chat_pipeline_extraction_preserves_public_response_shape(monkeypatch, tmp_path):
    _prepare_chat(monkeypatch, tmp_path)

    async def fake_answer(question, hits, history, quick_mode=False, subject=None):
        return "Resposta teste", None, "test-model"

    monkeypatch.setattr("app.routes.chat.answer_with_groq", fake_answer)

    response = TestClient(app).post(
        "/chat/chat-1/message",
        headers={"X-User-Id": "alice"},
        json={"message": "O que e derivada?"},
    )

    assert response.status_code == 200
    assert set(response.json()).issuperset(
        {"answer", "hits", "log", "model", "dok_level", "dok_confidence", "theme", "trace_id"}
    )
```

- [ ] **Step 2: Run RED/BASELINE**

Run:

```bash
python -m pytest apps/api/test_chat_learning_pipeline.py::test_chat_pipeline_extraction_preserves_public_response_shape -q
```

Expected: PASS as a baseline characterization test. This is acceptable because this task is a refactor; it locks existing behavior before moving code.

- [ ] **Step 3: Extract pipeline service**

Move orchestration from `send_message` into `process_chat_message`. Keep route responsible for:

- validating `chat_id`;
- validating dependency-provided `user_id`;
- calling `process_chat_message`;
- mapping returned dict to `MessageResponse`;
- raising the same HTTP errors.

Do not change response shape, token increment behavior, chat transcript persistence, or RAG/quick behavior.

- [ ] **Step 4: Run GREEN**

```bash
python -m pytest apps/api/test_chat_learning_pipeline.py apps/api/test_chat_persistence.py -q
```

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add apps/api/app/services/chat_pipeline.py apps/api/app/routes/chat.py apps/api/test_chat_learning_pipeline.py apps/api/test_chat_persistence.py
git commit -m "refactor: extract chat pipeline service"
```

---

