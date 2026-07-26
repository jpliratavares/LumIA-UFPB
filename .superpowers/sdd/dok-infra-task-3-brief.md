### Task 3: Link Chat Metrics to Persisted Interactions

**Files:**
- Modify: `apps/api/app/routes/chat.py`
- Modify: `apps/api/test_chat_learning_pipeline.py`

**Interfaces:**
- Consumes: `save_pipeline_metrics(..., interaction_id: str | None = None)`
- Produces: successful chat metrics rows with `interaction_id` pointing to `student_interactions.interaction_id`.

- [ ] **Step 1: Write failing route test**

Add assertion to `test_chat_message_persists_dok_interaction_profile_and_metrics` in `apps/api/test_chat_learning_pipeline.py`:

```python
with sqlite3.connect(db_path) as connection:
    row = connection.execute(
        "select trace_id, status, interaction_id from pipeline_metrics"
    ).fetchone()
assert row[2] == interactions[0]["interaction_id"]
```

Ensure the pre-interaction RAG failure test asserts `interaction_id is None`.

- [ ] **Step 2: Run RED**

Run: `python -m pytest apps/api/test_chat_learning_pipeline.py -q`

Expected: FAIL because chat route does not pass the persisted interaction id to metrics.

- [ ] **Step 3: Implement route linking**

In `send_message`, capture the return value from `save_student_interaction()`:

```python
saved_interaction = save_student_interaction(...)
interaction_id = saved_interaction["interaction_id"]
```

Pass `interaction_id` into `_save_metrics()` on success. Update `_save_metrics()` signature to accept and forward `interaction_id`.

For `groq_error`, retrieval failure, and persistence failure before interaction save, pass `interaction_id=None`.

- [ ] **Step 4: Run GREEN**

Run:

```bash
python -m pytest apps/api/test_chat_learning_pipeline.py apps/api/test_learning_store.py -q
```

Expected: PASS.

- [ ] **Step 5: Commit**

Run:

```bash
git add apps/api/app/routes/chat.py apps/api/test_chat_learning_pipeline.py
git commit -m "fix: link pipeline metrics to interactions"
```


