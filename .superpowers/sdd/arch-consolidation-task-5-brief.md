### Task 5: Profile Rebuild from Academic Profile Evidence

**Files:**
- Modify: `apps/api/app/services/learning_store.py`
- Modify: `apps/api/app/services/cognitive_progression_service.py`
- Modify: `apps/api/test_learning_store.py`
- Modify: `apps/api/test_cognitive_progression_service.py`

**Interfaces:**
- Produces:

```python
list_academic_interactions_by_profile_id(profile_id: str, limit: int | None = None) -> list[dict]
rebuild_learning_profile_by_profile_id(profile_id: str, model: str | None, lumia_version: str | None) -> dict | None
```

- [ ] **Step 1: Write failing academic-only rebuild tests**

Add to `apps/api/test_learning_store.py`:

```python
def test_profile_rebuild_uses_only_learning_eligible_academic_interactions(tmp_path):
    learning_store.init_learning_store(tmp_path / "learning.sqlite3")
    student = learning_store.upsert_student("alice", "alice.sigaa", "Alice", "student", [])

    learning_store.save_student_interaction(
        student_id="alice",
        profile_id=student["profile_id"],
        chat_id="chat-1",
        question="Oi",
        answer="Ola",
        dok_level=1,
        dok_confidence=0.6,
        interaction_type="operational",
        interaction_type_confidence=0.9,
        interaction_type_reason="greeting",
        learning_eligible=False,
        theme=None,
        subject="CALCULO_I",
        model="test-model",
        lumia_version="test-version",
        trace_id="trace-operational",
    )
    learning_store.save_student_interaction(
        student_id="alice",
        profile_id=student["profile_id"],
        chat_id="chat-1",
        question="O que e derivada?",
        answer="Answer",
        dok_level=1,
        dok_confidence=0.6,
        interaction_type="academic",
        interaction_type_confidence=0.9,
        interaction_type_reason="academic content",
        learning_eligible=True,
        theme=None,
        subject="CALCULO_I",
        model="test-model",
        lumia_version="test-version",
        trace_id="trace-academic",
    )

    profile = learning_store.rebuild_learning_profile_by_profile_id(
        student["profile_id"],
        model="test-model",
        lumia_version="test-version",
    )

    assert json.loads(profile["dok_distribution_json"])["total"] == 1
    assert profile["source_interaction_count"] == 1
```

- [ ] **Step 2: Run RED**

```bash
python -m pytest apps/api/test_learning_store.py::test_profile_rebuild_uses_only_learning_eligible_academic_interactions -q
```

Expected: FAIL because profile rebuild does not filter academic eligibility by profile helper.

- [ ] **Step 3: Implement academic-only rebuild**

In `learning_store.py`:

- add `list_academic_interactions_by_profile_id`;
- update rebuild to use only `interaction_type='academic' AND learning_eligible=1`;
- compute `source_interaction_count`;
- compute `source_interaction_hash` from stable ordered `interaction_id`, `dok_level`, `dok_confidence`, `dok_source`, and `timestamp`;
- keep `rebuild_learning_profile(student_id, ...)` as a compatibility wrapper.

In `cognitive_progression_service.py`:

- keep analyzer deterministic for input rows;
- do not read from memory or external services.

- [ ] **Step 4: Run GREEN**

```bash
python -m pytest apps/api/test_learning_store.py apps/api/test_cognitive_progression_service.py -q
```

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add apps/api/app/services/learning_store.py apps/api/app/services/cognitive_progression_service.py apps/api/test_learning_store.py apps/api/test_cognitive_progression_service.py
git commit -m "feat: rebuild profiles from academic profile evidence"
```

---

