# DOK Infrastructure Correction Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Correct the DOK scientific fallback, enforce SQLite relational integrity, and document `StudentLearningProfile` as derived cache without adding the pedagogical intervention engine.

**Architecture:** Keep the existing FastAPI chat pipeline and learning services, but tighten contracts at the DOK service and SQLite schema boundaries. Use `profile_id` as the learning-domain parent key and `interaction_id` as the metrics link when an interaction exists; failed pre-interaction metrics remain nullable. Treat profiles as rebuildable cache derived from `student_interactions`.

**Tech Stack:** FastAPI, Python standard `sqlite3`, pytest, existing Vite/React frontend unchanged.

## Global Constraints

- Branch: `feature/dok-persistence-progression`.
- Do not implement active pedagogical interventions in this round.
- DOK LLM path is the scientific classifier; fallback is conservative only.
- Fallback must not infer DOK 3 from verbs such as `justifique`, `analise`, or `avalie` alone.
- Fallback ambiguous cases return DOK 2 with low confidence and `source="heuristic"`.
- SQLite foreign keys must be enabled on every learning-store connection.
- `students.profile_id` is the learning-domain parent key.
- `student_interactions.profile_id` must reference `students.profile_id`.
- `student_learning_profiles.profile_id` must reference `students.profile_id`.
- `pipeline_metrics.interaction_id` is nullable and references `student_interactions.interaction_id` when present.
- `StudentLearningProfile` is cache derived from `student_interactions`, not source of truth.
- Preserve existing chat/RAG/SIGAA behavior except for schema integrity and metadata linking.
- Tests must be written and observed failing before production implementation.

---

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

---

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

---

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

---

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

---

### Task 5: Documentation Update

**Files:**
- Modify: `docs/architecture/dok_learning_pipeline.md`
- Modify: `docs/superpowers/specs/2026-07-25-dok-infrastructure-correction-design.md` if implementation choices need clarification.

**Interfaces:**
- Documents final contracts.

- [ ] **Step 1: Update architecture docs**

Update `docs/architecture/dok_learning_pipeline.md` to state:

- DOK is LLM-first and classified by cognitive load.
- heuristic fallback is conservative and not a scientific classifier.
- SQLite uses database-enforced FKs with `PRAGMA foreign_keys = ON`.
- `students.profile_id` is the learning-domain parent key.
- `pipeline_metrics.interaction_id` is nullable for pre-interaction failures and FK-linked when present.
- `student_learning_profiles` is derived cache and can be rebuilt from `student_interactions`.

- [ ] **Step 2: Run doc check**

Run: `git diff --check docs/architecture/dok_learning_pipeline.md docs/superpowers/specs/2026-07-25-dok-infrastructure-correction-design.md`

Expected: no output.

- [ ] **Step 3: Commit**

Run:

```bash
git add docs/architecture/dok_learning_pipeline.md docs/superpowers/specs/2026-07-25-dok-infrastructure-correction-design.md
git commit -m "docs: align dok infrastructure architecture"
```

---

### Task 6: Final Verification

**Files:**
- Modify only if verification reveals defects.

**Interfaces:**
- Confirms all corrected infrastructure contracts.

- [ ] **Step 1: Run focused backend verification**

Run:

```bash
python -m pytest apps/api/test_dok_service.py apps/api/test_learning_store.py apps/api/test_cognitive_progression_service.py apps/api/test_chat_learning_pipeline.py apps/api/test_student_login_persistence.py apps/api/test_chat_persistence.py apps/api/test_analytics_categorization.py apps/api/test_llm_groq_retry.py -q
```

Expected: PASS.

- [ ] **Step 2: Run Node API tests**

Run: `npm --prefix apps/api test`

Expected: PASS.

- [ ] **Step 3: Run frontend build**

Run: `npm --prefix apps/web run build`

Expected: PASS.

- [ ] **Step 4: Run full Python suite**

Run: `python -m pytest apps/api -q`

Expected: new tests pass. The known SIGAA course-name tests may still fail unless separately fixed.

- [ ] **Step 5: Commit final fixes if needed**

If final verification requires code changes:

```bash
git add <fixed-files>
git commit -m "fix: stabilize dok infrastructure correction"
```
