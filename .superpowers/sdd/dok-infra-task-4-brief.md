### Task 4: Learning Profile as Derived Cache

**Files:**
- Modify: `apps/api/app/services/cognitive_progression_service.py`
- Modify: `apps/api/app/services/learning_store.py`
- Modify: `apps/api/test_cognitive_progression_service.py`
- Modify: `apps/api/test_learning_store.py`

**Interfaces:**
- Produces: `rebuild_learning_profile(student_id: str, model: str | None, lumia_version: str | None) -> dict | None` in `learning_store.py` or a small service-local helper if cleaner.

- [ ] **Step 1: Write failing cache rebuild test**

Add test to `apps/api/test_learning_store.py`:

```python
def test_learning_profile_is_rebuildable_cache_from_interactions(tmp_path):
    learning_store.init_learning_store(tmp_path / "learning.sqlite3")
    student = learning_store.upsert_student(
        "alice", "alice.sigaa", "Alice", "student", ["CALCULO_I"]
    )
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

    rebuilt = learning_store.rebuild_learning_profile(
        "alice",
        model="test-model",
        lumia_version="test-version",
    )

    assert rebuilt["profile_id"] == student["profile_id"]
    assert rebuilt["analysis_version"] == "cognitive_progression_v1"
    assert json.loads(rebuilt["dok_distribution_json"])["total"] == 1
```

- [ ] **Step 2: Run RED**

Run: `python -m pytest apps/api/test_learning_store.py -q`

Expected: FAIL because `rebuild_learning_profile` does not exist.

- [ ] **Step 3: Implement rebuild helper**

Add `rebuild_learning_profile()` to `learning_store.py`. It should:

- fetch the student;
- return `None` if no student exists;
- list interactions from `student_interactions`;
- call `analyze_cognitive_progression()` and `build_dok_distribution()`;
- call `save_student_learning_profile()`;
- return the saved profile row.

Avoid circular imports by importing cognitive progression functions inside the helper.

- [ ] **Step 4: Run GREEN**

Run: `python -m pytest apps/api/test_learning_store.py apps/api/test_cognitive_progression_service.py -q`

Expected: PASS.

- [ ] **Step 5: Commit**

Run:

```bash
git add apps/api/app/services/learning_store.py apps/api/test_learning_store.py
git commit -m "feat: rebuild learning profile cache"
```


