### Task 2: Profile-Scoped Identity Helpers

**Files:**
- Modify: `apps/api/app/services/learning_store.py`
- Modify: `apps/api/test_learning_store.py`
- Modify: `apps/api/test_student_login_persistence.py`

**Interfaces:**
- Produces:

```python
get_student_by_user_id(user_id: str) -> dict | None
get_student_by_profile_id(profile_id: str) -> dict | None
resolve_profile_id(user_id: str) -> str | None
ensure_student_for_user(user_id: str, subjects: list[str]) -> dict
list_student_interactions_by_profile_id(profile_id: str, limit: int | None = 100) -> list[dict]
get_student_learning_profile_by_profile_id(profile_id: str) -> dict | None
```

- [ ] **Step 1: Write failing profile identity tests**

Add to `apps/api/test_learning_store.py`:

```python
def test_profile_identity_helpers_resolve_user_boundary_and_profile_reads(tmp_path):
    learning_store.init_learning_store(tmp_path / "learning.sqlite3")
    student = learning_store.upsert_student("alice", "alice.sigaa", "Alice", "student", ["CALCULO_I"])

    assert learning_store.resolve_profile_id("alice") == student["profile_id"]
    assert learning_store.resolve_profile_id("missing") is None
    assert learning_store.get_student_by_user_id("alice")["profile_id"] == student["profile_id"]
    assert learning_store.get_student_by_profile_id(student["profile_id"])["student_id"] == "alice"

    learning_store.save_student_interaction(
        student_id="alice",
        profile_id=student["profile_id"],
        chat_id="chat-1",
        question="O que e derivada?",
        answer="Answer",
        dok_level=1,
        dok_confidence=0.6,
        theme=None,
        subject="CALCULO_I",
        model="test-model",
        lumia_version="test-version",
        trace_id="trace-1",
    )

    interactions = learning_store.list_student_interactions_by_profile_id(student["profile_id"])
    assert len(interactions) == 1
    assert interactions[0]["profile_id"] == student["profile_id"]
```

- [ ] **Step 2: Run RED**

```bash
python -m pytest apps/api/test_learning_store.py::test_profile_identity_helpers_resolve_user_boundary_and_profile_reads -q
```

Expected: FAIL because the helper names do not exist.

- [ ] **Step 3: Implement helpers and wrappers**

Implement profile helpers in `learning_store.py`. Keep existing `get_student(student_id)`, `list_student_interactions(student_id)`, `get_student_learning_profile(student_id)`, and `rebuild_learning_profile(student_id, ...)` as compatibility wrappers that resolve `student_id` to `profile_id`.

`ensure_student_for_user()` must call `get_student_by_user_id()` and `upsert_student()` with `sigaa_user_id=user_id`, `name=user_id`, `role="student"`.

- [ ] **Step 4: Run GREEN**

```bash
python -m pytest apps/api/test_learning_store.py apps/api/test_student_login_persistence.py -q
```

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add apps/api/app/services/learning_store.py apps/api/test_learning_store.py apps/api/test_student_login_persistence.py
git commit -m "feat: add profile scoped learning identity helpers"
```

---

