# Architectural Consolidation and Scientific Traceability Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Consolidate LumIA's learning architecture so identity, evidence, inference, and observability are separated, profile-scoped, relationally safe, and scientifically traceable.

**Architecture:** Keep public chat/SIGAA APIs unchanged. Add profile-scoped internal contracts, richer SQLite constraints/metadata, academic-vs-operational evidence filtering, and small pipeline services around the existing route behavior. Shared schema work lands first; subsequent offices wire their behavior through those contracts.

**Tech Stack:** FastAPI, Python `sqlite3`, pytest, existing Groq/Chroma/RAG services, Vite/React unchanged.

## Global Constraints

- Branch: `feature/architecture-consolidation-scientific-traceability`.
- Do not alter public HTTP APIs or visible user behavior.
- Do not implement Out-of-Order DOK, Semantic Recurrence, or the Pedagogical Intervention Engine.
- Do not remove existing tests.
- Use TDD: write and run failing tests before production code.
- `profile_id` is the permanent LumIA learning identity.
- Public `user_id`/RA remains an external/institutional identity and is resolved server-side to `profile_id`.
- Never trust a client-provided `profile_id`.
- SQLite must enforce foreign keys, constraints, and identity consistency.
- The DOK LLM path is the scientific classifier.
- DOK fallback is conservative and must not return DOK 3 or DOK 4.
- Persist DOK provenance: source, methodology version, prompt version, classifier model, rationale.
- `student_learning_profiles` is a rebuildable cache, not source of truth.
- Only academic/learning-eligible interactions feed profile rebuild and DOK distribution.
- Operational interactions still receive normal chat responses and observability.
- Keep answer model separate from DOK classifier model.
- Legacy rows without reliable metadata must be marked as `legacy` or ineligible; do not fabricate provenance.
- Ignore unrelated local `token_limits.json` changes and `.superpowers/sdd/*` scratch files unless a task explicitly creates new scratch handoffs.

---

## File Structure

- Modify: `apps/api/app/services/learning_store.py`
  - Owns SQLite schema, migrations, profile-scoped learning helpers, WAL/busy timeout pragmas, and storage validation.
- Modify: `apps/api/app/services/dok_service.py`
  - Owns DOK result metadata, fallback policy, methodology constants, classifier model metadata.
- Modify: `apps/api/app/prompts/dok.py`
  - Owns DOK prompt version and prompt text contract.
- Create: `apps/api/app/services/interaction_semantics_service.py`
  - Owns academic/operational classification and learning eligibility.
- Create: `apps/api/app/services/question_analysis_service.py`
  - Combines DOK, theme, prompt route, and interaction semantics for the chat pipeline.
- Create: `apps/api/app/services/learning_recording_service.py`
  - Persists interactions, gates profile rebuild by eligibility, and reports granular statuses.
- Create: `apps/api/app/services/pipeline_observer.py`
  - Builds and persists pipeline metrics payloads.
- Create: `apps/api/app/services/chat_pipeline.py`
  - Internal orchestrator preserving existing route behavior.
- Modify: `apps/api/app/routes/chat.py`
  - Becomes a thinner adapter after pipeline extraction.
- Modify: tests under `apps/api/test_*.py`
  - Add focused tests per office and keep existing integration tests passing.
- Modify: `docs/architecture/dok_learning_pipeline.md`
  - Document final contracts and schema.

---

### Task 1: Data Integrity Schema V3

**Files:**
- Modify: `apps/api/app/services/learning_store.py`
- Modify: `apps/api/test_learning_store.py`

**Interfaces:**
- Produces schema columns needed by subsequent offices:
  - `student_interactions.dok_source`
  - `student_interactions.dok_methodology_version`
  - `student_interactions.dok_prompt_version`
  - `student_interactions.dok_classifier_model`
  - `student_interactions.dok_rationale`
  - `student_interactions.interaction_type`
  - `student_interactions.interaction_type_confidence`
  - `student_interactions.interaction_type_reason`
  - `student_interactions.learning_eligible`
  - `student_learning_profiles.source_interaction_count`
  - `student_learning_profiles.source_interaction_hash`
  - `student_learning_profiles.computed_at`
  - `pipeline_metrics.profile_id`
  - `pipeline_metrics.stage_statuses_json`
  - `pipeline_metrics.classifier_metadata_json`
  - `pipeline_metrics.analysis_metadata_json`
- Preserves existing helpers as compatibility wrappers.

- [ ] **Step 1: Write failing schema integrity tests**

Add tests to `apps/api/test_learning_store.py`:

```python
def test_learning_store_schema_v3_constraints_indexes_and_pragmas(tmp_path):
    db_path = tmp_path / "learning.sqlite3"
    learning_store.init_learning_store(db_path)

    with learning_store._connect() as connection:
        assert connection.execute("PRAGMA foreign_keys").fetchone()[0] == 1
        assert connection.execute("PRAGMA busy_timeout").fetchone()[0] >= 1000
        journal_mode = connection.execute("PRAGMA journal_mode").fetchone()[0].lower()
        assert journal_mode in {"wal", "delete", "truncate", "persist", "memory", "off"}

        interaction_columns = {
            row[1] for row in connection.execute("PRAGMA table_info(student_interactions)")
        }
        assert {
            "dok_source",
            "dok_methodology_version",
            "dok_prompt_version",
            "dok_classifier_model",
            "dok_rationale",
            "interaction_type",
            "interaction_type_confidence",
            "interaction_type_reason",
            "learning_eligible",
        }.issubset(interaction_columns)

        profile_columns = {
            row[1] for row in connection.execute("PRAGMA table_info(student_learning_profiles)")
        }
        assert {"source_interaction_count", "source_interaction_hash", "computed_at"}.issubset(profile_columns)

        metric_columns = {
            row[1] for row in connection.execute("PRAGMA table_info(pipeline_metrics)")
        }
        assert {
            "profile_id",
            "stage_statuses_json",
            "classifier_metadata_json",
            "analysis_metadata_json",
        }.issubset(metric_columns)

        indexes = {
            row[1] for row in connection.execute("PRAGMA index_list(student_interactions)")
        }
        assert "idx_student_interactions_profile_type_timestamp" in indexes
        assert "idx_student_interactions_profile_timestamp" in indexes
```

Add direct-SQL constraint tests:

```python
def test_learning_store_rejects_invalid_dok_confidence_type_and_status_direct_sql(tmp_path):
    learning_store.init_learning_store(tmp_path / "learning.sqlite3")
    student = learning_store.upsert_student("alice", "alice.sigaa", "Alice", "student", ["CALCULO_I"])

    with learning_store._connect() as connection:
        with pytest.raises(sqlite3.IntegrityError):
            connection.execute(
                """
                INSERT INTO student_interactions
                    (interaction_id, profile_id, chat_id, question, answer, dok_level,
                     dok_confidence, dok_source, dok_methodology_version, dok_rationale,
                     interaction_type, interaction_type_confidence, learning_eligible, timestamp)
                VALUES ('i1', ?, 'chat', 'q', 'a', 5, 0.5, 'heuristic', 'v', 'r',
                        'academic', 1.0, 1, 1.0)
                """,
                (student["profile_id"],),
            )
        with pytest.raises(sqlite3.IntegrityError):
            connection.execute(
                """
                INSERT INTO student_interactions
                    (interaction_id, profile_id, chat_id, question, answer, dok_level,
                     dok_confidence, dok_source, dok_methodology_version, dok_rationale,
                     interaction_type, interaction_type_confidence, learning_eligible, timestamp)
                VALUES ('i2', ?, 'chat', 'q', 'a', 2, 1.5, 'heuristic', 'v', 'r',
                        'academic', 1.0, 1, 1.0)
                """,
                (student["profile_id"],),
            )
        with pytest.raises(sqlite3.IntegrityError):
            connection.execute(
                """
                INSERT INTO pipeline_metrics
                    (trace_id, profile_id, pipeline_times_json, tokens_json,
                     processing_times_json, status, created_at)
                VALUES ('t1', ?, '{}', '{}', '{}', 'unknown', 1.0)
                """,
                (student["profile_id"],),
            )
```

Add identity mismatch tests:

```python
def test_learning_store_rejects_profile_user_mismatch_when_student_id_is_present(tmp_path):
    learning_store.init_learning_store(tmp_path / "learning.sqlite3")
    alice = learning_store.upsert_student("alice", "alice.sigaa", "Alice", "student", [])
    learning_store.upsert_student("bob", "bob.sigaa", "Bob", "student", [])

    with pytest.raises(sqlite3.IntegrityError):
        learning_store.save_student_interaction(
            student_id="bob",
            profile_id=alice["profile_id"],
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
```

- [ ] **Step 2: Run RED**

Run:

```bash
python -m pytest apps/api/test_learning_store.py -q
```

Expected: FAIL because columns, indexes, constraints, and mismatch enforcement are not complete.

- [ ] **Step 3: Implement schema V3 and migration**

In `learning_store.py`:

- set `PRAGMA busy_timeout = 5000` in `_connect()`;
- attempt `PRAGMA journal_mode = WAL` after opening local file-backed DB;
- add all V3 columns to `_create_current_tables`;
- add `CHECK` constraints:
  - `students.role IN ('student', 'teacher', 'admin')`;
  - `student_interactions.dok_level BETWEEN 1 AND 4`;
  - `student_interactions.dok_confidence BETWEEN 0 AND 1`;
  - `student_interactions.dok_source IN ('groq', 'heuristic', 'legacy', 'test')`;
  - `student_interactions.interaction_type IN ('academic', 'operational', 'legacy')`;
  - `student_interactions.interaction_type_confidence BETWEEN 0 AND 1`;
  - `student_interactions.learning_eligible IN (0, 1)`;
  - `pipeline_metrics.status IN ('success', 'error', 'groq_error', 'persistence_error')`;
- enforce `(profile_id, student_id)` consistency with `UNIQUE(profile_id, student_id)` on `students` and composite FKs from child rows that retain `student_id`;
- add nullable `pipeline_metrics.profile_id REFERENCES students(profile_id)`;
- create the indexes named in the tests;
- update `_is_current_schema()` to check the V3 columns, FKs, and required indexes;
- update `_migrate_legacy_schema()` to rebuild V3 tables, copy valid records, mark legacy provenance, mark legacy interactions `interaction_type='legacy'` and `learning_eligible=0`, then run `PRAGMA foreign_key_check`.

- [ ] **Step 4: Run GREEN**

Run:

```bash
python -m pytest apps/api/test_learning_store.py -q
```

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add apps/api/app/services/learning_store.py apps/api/test_learning_store.py
git commit -m "feat: consolidate learning store schema integrity"
```

---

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

### Task 4: Interaction Semantics Classifier

**Files:**
- Create: `apps/api/app/services/interaction_semantics_service.py`
- Modify: `apps/api/test_chat_learning_pipeline.py`
- Create: `apps/api/test_interaction_semantics_service.py`
- Modify: `apps/api/app/services/learning_store.py`

**Interfaces:**

```python
@dataclass(frozen=True)
class InteractionSemantics:
    kind: str
    confidence: float
    reason: str
    learning_eligible: bool

def classify_interaction_semantics(
    message: str,
    subject: str | None = None,
    recent_messages: list[dict] | None = None,
    answer_strategy: str | None = None,
) -> InteractionSemantics
```

- [ ] **Step 1: Write failing semantics unit tests**

Create `apps/api/test_interaction_semantics_service.py`:

```python
from app.services.interaction_semantics_service import classify_interaction_semantics


def test_academic_definition_is_learning_eligible():
    result = classify_interaction_semantics("O que e derivada?", subject="CALCULO_I")

    assert result.kind == "academic"
    assert result.learning_eligible is True
    assert result.confidence >= 0.7


def test_greeting_is_operational_and_not_learning_eligible():
    result = classify_interaction_semantics("Oi, tudo bem?", subject="CALCULO_I")

    assert result.kind == "operational"
    assert result.learning_eligible is False


def test_material_access_request_is_operational_even_if_subject_named():
    result = classify_interaction_semantics("Nao consigo acessar o material de CALCULO_I", subject="CALCULO_I")

    assert result.kind == "operational"
    assert result.learning_eligible is False


def test_ambiguous_message_defaults_to_operational():
    result = classify_interaction_semantics("Pode me ajudar?", subject="CALCULO_I")

    assert result.kind == "operational"
    assert result.learning_eligible is False
    assert result.confidence <= 0.5
```

- [ ] **Step 2: Run RED**

```bash
python -m pytest apps/api/test_interaction_semantics_service.py -q
```

Expected: FAIL because the module does not exist.

- [ ] **Step 3: Implement conservative classifier**

Create `interaction_semantics_service.py` with deterministic conservative rules:

- operational markers: greetings, thanks, login/access/upload/material/token/account/UI/schedule/grade/logistics;
- academic markers: definition/explain/solve/calculate/compare/analyze/exercise/question about the active subject;
- operational wins over academic when both appear;
- ambiguous defaults to operational with confidence `0.4`;
- academic confidence `0.8`, operational clear confidence `0.8`.

Update `save_student_interaction` to accept and persist:

```python
interaction_type: str = "academic"
interaction_type_confidence: float = 1.0
interaction_type_reason: str | None = None
learning_eligible: bool = True
```

- [ ] **Step 4: Run GREEN**

```bash
python -m pytest apps/api/test_interaction_semantics_service.py apps/api/test_learning_store.py -q
```

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add apps/api/app/services/interaction_semantics_service.py apps/api/app/services/learning_store.py apps/api/test_interaction_semantics_service.py apps/api/test_learning_store.py
git commit -m "feat: classify academic and operational interactions"
```

---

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

### Task 6: Question Analysis Integration

**Files:**
- Create: `apps/api/app/services/question_analysis_service.py`
- Modify: `apps/api/app/routes/chat.py`
- Modify: `apps/api/test_chat_learning_pipeline.py`
- Create: `apps/api/test_question_analysis_service.py`

**Interfaces:**

```python
@dataclass(frozen=True)
class QuestionAnalysis:
    dok: DOKClassification
    theme: str | None
    prompt_type: str
    expanded_query: str
    semantics: InteractionSemantics
    processing_times: dict[str, float]
    classifier_metadata: dict
    stage_statuses: dict

async def analyze_question(message: str, subject: str | None, history: list[dict]) -> QuestionAnalysis
```

- [ ] **Step 1: Write failing service integration tests**

Create `apps/api/test_question_analysis_service.py`:

```python
import asyncio

from app.services.dok_service import DOKClassification
from app.services.question_analysis_service import analyze_question


def test_question_analysis_returns_dok_semantics_and_stage_metadata(monkeypatch):
    async def fake_dok(message, subject=None):
        return DOKClassification(
            level=1,
            confidence=0.6,
            rationale="recall",
            source="heuristic",
            methodology_version="webb_dok_cognitive_load_v1",
            prompt_version=None,
            classifier_model=None,
        )

    async def fake_prompt(message, subject=None):
        return "quick", message

    monkeypatch.setattr("app.services.question_analysis_service.classify_dok", fake_dok)
    monkeypatch.setattr("app.services.question_analysis_service.classify_prompt", fake_prompt)
    monkeypatch.setattr("app.services.question_analysis_service.categorize_question", lambda message: "Definicao")

    result = asyncio.run(analyze_question("O que e derivada?", "CALCULO_I", []))

    assert result.dok.level == 1
    assert result.semantics.kind == "academic"
    assert result.prompt_type == "quick"
    assert result.classifier_metadata["dok_source"] == "heuristic"
    assert "dok_classification" in result.processing_times
    assert result.stage_statuses["dok_classification"] == "success"
```

- [ ] **Step 2: Run RED**

```bash
python -m pytest apps/api/test_question_analysis_service.py -q
```

Expected: FAIL because the service does not exist.

- [ ] **Step 3: Implement analysis service and route integration**

Create `question_analysis_service.py` and move the route's DOK, theme, prompt classification, and interaction semantics calls into `analyze_question`.

In `chat.py`, replace the local blocks with:

```python
analysis = await analyze_question(body.message, subject, chat["messages"])
dok = analysis.dok
theme = analysis.theme
prompt_tipo = analysis.prompt_type
query_expandida = analysis.expanded_query
processing_times.update(analysis.processing_times)
```

- [ ] **Step 4: Run GREEN**

```bash
python -m pytest apps/api/test_question_analysis_service.py apps/api/test_chat_learning_pipeline.py -q
```

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add apps/api/app/services/question_analysis_service.py apps/api/app/routes/chat.py apps/api/test_question_analysis_service.py apps/api/test_chat_learning_pipeline.py
git commit -m "feat: extract question analysis service"
```

---

### Task 7: Learning Recording and Observability

**Files:**
- Create: `apps/api/app/services/learning_recording_service.py`
- Create: `apps/api/app/services/pipeline_observer.py`
- Modify: `apps/api/app/routes/chat.py`
- Modify: `apps/api/app/services/learning_store.py`
- Modify: `apps/api/test_chat_learning_pipeline.py`
- Create: `apps/api/test_learning_recording_service.py`
- Create: `apps/api/test_pipeline_observer.py`

**Interfaces:**

```python
@dataclass(frozen=True)
class LearningRecordResult:
    interaction_id: str | None
    interaction_status: str
    profile_status: str

def record_learning_interaction(...) -> LearningRecordResult
```

```python
def save_pipeline_observation(
    trace_id: str,
    profile_id: str | None,
    interaction_id: str | None,
    request_status: str,
    stage_statuses: dict,
    classifier_metadata: dict,
    analysis_metadata: dict,
    ...
) -> dict
```

- [ ] **Step 1: Write failing recording tests**

Create `apps/api/test_learning_recording_service.py`:

```python
from app.services import learning_store
from app.services.learning_recording_service import record_learning_interaction


def test_operational_interaction_is_persisted_but_does_not_rebuild_profile(tmp_path):
    learning_store.init_learning_store(tmp_path / "learning.sqlite3")
    student = learning_store.upsert_student("alice", "alice.sigaa", "Alice", "student", [])

    result = record_learning_interaction(
        profile_id=student["profile_id"],
        user_id="alice",
        chat_id="chat-1",
        question="Oi",
        answer="Ola",
        dok_level=1,
        dok_confidence=0.6,
        dok_source="heuristic",
        dok_methodology_version="webb_dok_cognitive_load_v1",
        dok_prompt_version=None,
        dok_classifier_model=None,
        dok_rationale="recall",
        interaction_type="operational",
        interaction_type_confidence=0.9,
        interaction_type_reason="greeting",
        learning_eligible=False,
        theme=None,
        subject="CALCULO_I",
        answer_model="test-model",
        lumia_version="test-version",
        trace_id="trace-1",
    )

    assert result.interaction_status == "success"
    assert result.profile_status == "skipped"
    assert learning_store.get_student_learning_profile_by_profile_id(student["profile_id"]) is None
```

- [ ] **Step 2: Write failing observer tests**

Create `apps/api/test_pipeline_observer.py`:

```python
import json

from app.services import learning_store
from app.services.pipeline_observer import save_pipeline_observation


def test_pipeline_observer_persists_profile_stage_and_classifier_metadata(tmp_path):
    learning_store.init_learning_store(tmp_path / "learning.sqlite3")
    student = learning_store.upsert_student("alice", "alice.sigaa", "Alice", "student", [])

    metric = save_pipeline_observation(
        trace_id="trace-1",
        profile_id=student["profile_id"],
        interaction_id=None,
        user_id="alice",
        chat_id="chat-1",
        subject="CALCULO_I",
        pipeline_times={"total": 0.1},
        tokens={"total_tokens": 1},
        processing_times={"dok_classification": 0.01},
        request_status="success",
        stage_statuses={"dok_classification": "success"},
        classifier_metadata={"dok_source": "heuristic"},
        analysis_metadata={"profile_rebuild": "skipped"},
        model="test-model",
        lumia_version="test-version",
    )

    assert metric["profile_id"] == student["profile_id"]
    assert json.loads(metric["stage_statuses_json"])["dok_classification"] == "success"
    assert json.loads(metric["classifier_metadata_json"])["dok_source"] == "heuristic"
```

- [ ] **Step 3: Run RED**

```bash
python -m pytest apps/api/test_learning_recording_service.py apps/api/test_pipeline_observer.py -q
```

Expected: FAIL because services do not exist.

- [ ] **Step 4: Implement services and route wiring**

Create `learning_recording_service.py`:

- resolve student from `profile_id`;
- persist all interactions with semantics and DOK provenance;
- rebuild profile only when `learning_eligible`;
- return `profile_status` values: `rebuilt`, `skipped`, `error`.

Create `pipeline_observer.py`:

- wrap `save_pipeline_metrics`;
- include profile/stage/classifier/analysis metadata.

Update `chat.py`:

- pass DOK provenance and interaction semantics into `record_learning_interaction`;
- call `save_pipeline_observation` in success and error paths.

- [ ] **Step 5: Run GREEN**

```bash
python -m pytest apps/api/test_learning_recording_service.py apps/api/test_pipeline_observer.py apps/api/test_chat_learning_pipeline.py -q
```

Expected: PASS.

- [ ] **Step 6: Commit**

```bash
git add apps/api/app/services/learning_recording_service.py apps/api/app/services/pipeline_observer.py apps/api/app/routes/chat.py apps/api/app/services/learning_store.py apps/api/test_learning_recording_service.py apps/api/test_pipeline_observer.py apps/api/test_chat_learning_pipeline.py
git commit -m "feat: record learning and observability outcomes"
```

---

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

### Task 9: Documentation and Final Verification

**Files:**
- Modify: `docs/architecture/dok_learning_pipeline.md`
- Modify: `docs/superpowers/specs/2026-07-25-architectural-consolidation-scientific-traceability-design.md` only if implementation choices need clarification.

**Interfaces:**
- Documents final persistence, profile identity, DOK traceability, interaction semantics, cognitive rebuild, pipeline offices, and observability.

- [ ] **Step 1: Update architecture docs**

Update `docs/architecture/dok_learning_pipeline.md` to include:

- `profile_id` as learning identity and `user_id`/RA as external boundary identity;
- final SQLite tables, FKs, CHECKs, indexes, WAL policy;
- DOK provenance columns and methodology/prompt versions;
- academic vs operational interaction semantics;
- profile rebuild from persisted academic evidence only;
- pipeline service boundaries and trace observability;
- legacy migration policy.

- [ ] **Step 2: Run doc check**

```bash
git diff --check docs/architecture/dok_learning_pipeline.md docs/superpowers/specs/2026-07-25-architectural-consolidation-scientific-traceability-design.md
```

Expected: no output.

- [ ] **Step 3: Commit docs**

```bash
git add docs/architecture/dok_learning_pipeline.md docs/superpowers/specs/2026-07-25-architectural-consolidation-scientific-traceability-design.md
git commit -m "docs: document consolidated learning architecture"
```

- [ ] **Step 4: Run focused backend verification**

```bash
python -m pytest apps/api/test_dok_service.py apps/api/test_learning_store.py apps/api/test_interaction_semantics_service.py apps/api/test_question_analysis_service.py apps/api/test_learning_recording_service.py apps/api/test_pipeline_observer.py apps/api/test_cognitive_progression_service.py apps/api/test_chat_learning_pipeline.py apps/api/test_student_login_persistence.py apps/api/test_chat_persistence.py apps/api/test_analytics_categorization.py apps/api/test_llm_groq_retry.py -q
```

Expected: PASS.

- [ ] **Step 5: Run existing Node and frontend checks**

```bash
npm --prefix apps/api test
npm --prefix apps/web run build
```

Expected: PASS. Existing build warnings about Browserslist/chunk size may remain.

- [ ] **Step 6: Run full Python suite**

```bash
python -m pytest apps/api -q
```

Expected: all new and updated tests pass. If existing SIGAA tests remain stale around normalized course names or `profile_id`, report exact failures and decide whether to update them in this branch.

- [ ] **Step 7: Final review**

Generate a final review package from the branch base to HEAD and dispatch a whole-branch reviewer. Fix Critical/Important findings before completion.
