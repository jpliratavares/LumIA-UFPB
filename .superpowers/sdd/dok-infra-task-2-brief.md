### Task 2: SQLite Foreign Keys and Interaction Linking

**Files:**
- Modify: `apps/api/app/services/learning_store.py`
- Modify: `apps/api/test_learning_store.py`

**Interfaces:**
- Preserves existing helper names where possible.
- Extends: `save_pipeline_metrics(..., interaction_id: str | None = None) -> dict`
- Produces: foreign-key-enforced schema for new databases.

- [ ] **Step 1: Write failing FK tests**

Add tests to `apps/api/test_learning_store.py`:

```python
def test_foreign_keys_reject_orphan_interaction_and_profile(tmp_path):
    learning_store.init_learning_store(tmp_path / "learning.sqlite3")

    with pytest.raises(sqlite3.IntegrityError):
        learning_store.save_student_interaction(
            student_id="missing",
            profile_id="missing-profile",
            chat_id="chat-1",
            question="Question",
            answer="Answer",
            dok_level=2,
            dok_confidence=0.4,
            theme=None,
            subject="CALCULO_I",
            model="test-model",
            lumia_version="test-version",
            trace_id="trace-orphan",
        )

    with pytest.raises(sqlite3.IntegrityError):
        learning_store.save_student_learning_profile(
            student_id="missing",
            profile_id="missing-profile",
            cognitive_profile={"cache": True},
            dok_distribution={"total": 0},
            analysis_version="cognitive_progression_v1",
            model="test-model",
            lumia_version="test-version",
        )


def test_pipeline_metrics_interaction_id_fk_is_enforced_but_nullable(tmp_path):
    learning_store.init_learning_store(tmp_path / "learning.sqlite3")
    student = learning_store.upsert_student(
        "alice", "alice.sigaa", "Alice", "student", ["CALCULO_I"]
    )
    interaction = learning_store.save_student_interaction(
        student_id="alice",
        profile_id=student["profile_id"],
        chat_id="chat-1",
        question="Question",
        answer="Answer",
        dok_level=2,
        dok_confidence=0.4,
        theme=None,
        subject="CALCULO_I",
        model="test-model",
        lumia_version="test-version",
        trace_id="trace-1",
    )

    nullable = learning_store.save_pipeline_metrics(
        trace_id="trace-pre-interaction",
        student_id="alice",
        chat_id="chat-1",
        subject="CALCULO_I",
        pipeline_times={"total": 0.1},
        tokens={"total_tokens": 1},
        processing_times={},
        status="error",
        model=None,
        lumia_version="test-version",
        interaction_id=None,
    )
    linked = learning_store.save_pipeline_metrics(
        trace_id="trace-linked",
        student_id="alice",
        chat_id="chat-1",
        subject="CALCULO_I",
        pipeline_times={"total": 0.1},
        tokens={"total_tokens": 1},
        processing_times={},
        status="success",
        model="test-model",
        lumia_version="test-version",
        interaction_id=interaction["interaction_id"],
    )

    assert nullable["interaction_id"] is None
    assert linked["interaction_id"] == interaction["interaction_id"]
    with pytest.raises(sqlite3.IntegrityError):
        learning_store.save_pipeline_metrics(
            trace_id="trace-orphan-metric",
            student_id="alice",
            chat_id="chat-1",
            subject="CALCULO_I",
            pipeline_times={"total": 0.1},
            tokens={"total_tokens": 1},
            processing_times={},
            status="success",
            model="test-model",
            lumia_version="test-version",
            interaction_id="missing-interaction",
        )
```

- [ ] **Step 2: Run RED**

Run: `python -m pytest apps/api/test_learning_store.py -q`

Expected: FAIL because schema currently has no FK constraints and `save_pipeline_metrics` has no `interaction_id` parameter.

- [ ] **Step 3: Implement FK schema and connection pragma**

Update `_connect()` to execute `PRAGMA foreign_keys = ON`.

For clean/new databases, update schema to:

- `students.profile_id TEXT PRIMARY KEY`
- `student_id TEXT NOT NULL UNIQUE`
- `student_interactions.profile_id TEXT NOT NULL REFERENCES students(profile_id)`
- `student_interactions.interaction_id TEXT NOT NULL UNIQUE`
- `student_learning_profiles.profile_id TEXT NOT NULL UNIQUE REFERENCES students(profile_id)`
- `pipeline_metrics.interaction_id TEXT REFERENCES student_interactions(interaction_id)`

Keep integer `id` columns only if they do not conflict with `profile_id` being the parent key; otherwise use `profile_id` as the primary key on `students` and keep `id` on child tables.

Add `interaction_id` column to `pipeline_metrics` schema and helper. Existing databases may be handled with idempotent `ALTER TABLE pipeline_metrics ADD COLUMN interaction_id TEXT` if the column is absent, but FK tests are on fresh DBs.

- [ ] **Step 4: Run GREEN**

Run: `python -m pytest apps/api/test_learning_store.py -q`

Expected: PASS.

- [ ] **Step 5: Commit**

Run:

```bash
git add apps/api/app/services/learning_store.py apps/api/test_learning_store.py
git commit -m "fix: enforce learning store foreign keys"
```


