# DOK Persistence and Cognitive Progression Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Implement DOK classification, SQLite learning persistence, first-version cognitive progression analysis, prompt separation, conservative UI updates, and architecture documentation.

**Architecture:** Add a small SQLite persistence service with idempotent schema initialization and focused CRUD helpers. Keep the existing chat/RAG flow intact, then add DOK classification, student creation on SIGAA login, interaction/profile/metrics persistence, and optional response metadata. Prompt text moves into responsibility-specific modules while `llm_service.py` remains the integration layer.

**Tech Stack:** FastAPI, Python standard `sqlite3`, Pydantic, pytest/unittest, Vite, React, TypeScript, Tailwind/shadcn, ChromaDB retained for existing question analytics.

## Global Constraints

- Branch: `feature/dok-persistence-progression`.
- New persistence must use SQLite.
- Do not replace existing ChromaDB analytics persistence.
- Preserve existing chat, SIGAA login, token limits, RAG, and analytics behavior.
- Do not include pre-existing local changes to `.env.example` or `token_limits.json` in commits.
- DOK levels must be integers 1, 2, 3, or 4.
- DOK confidence must be persisted as a float clamped to `0.0..1.0`.
- `profile_id` must be a UUID generated once on first login and reused on subsequent logins.
- LumIA version must come from FastAPI app version or a single backend helper, not hard-coded separately in each route.
- Tests must be written and observed failing before production implementation.
- Baseline known issue: full `python -m pytest apps/api -q` has 3 pre-existing SIGAA failures about space-normalized course names. Do not treat those as regressions unless the task touches that behavior.

---

### Task 1: SQLite Learning Store

**Files:**
- Create: `apps/api/app/services/learning_store.py`
- Create: `apps/api/test_learning_store.py`
- Modify: `apps/api/app/config.py`

**Interfaces:**
- Produces: `init_learning_store(db_path: Path | str | None = None) -> None`
- Produces: `upsert_student(student_id: str, sigaa_user_id: str, name: str, role: str, subjects: list[str]) -> dict`
- Produces: `get_student(student_id: str) -> dict | None`
- Produces: `save_student_interaction(...) -> dict`
- Produces: `list_student_interactions(student_id: str, limit: int = 100) -> list[dict]`
- Produces: `save_student_learning_profile(...) -> dict`
- Produces: `get_student_learning_profile(student_id: str) -> dict | None`
- Produces: `save_pipeline_metrics(...) -> dict`

- [ ] **Step 1: Write failing tests for schema and student upsert**

Create `apps/api/test_learning_store.py` with:

```python
import json
import sqlite3

from app.services import learning_store


def test_init_learning_store_creates_required_tables(tmp_path):
    db_path = tmp_path / "learning.sqlite3"

    learning_store.init_learning_store(db_path)

    with sqlite3.connect(db_path) as conn:
        tables = {
            row[0]
            for row in conn.execute(
                "select name from sqlite_master where type = 'table'"
            ).fetchall()
        }

    assert {
        "students",
        "student_interactions",
        "student_learning_profiles",
        "pipeline_metrics",
    }.issubset(tables)


def test_upsert_student_generates_and_reuses_profile_id(tmp_path):
    db_path = tmp_path / "learning.sqlite3"
    learning_store.init_learning_store(db_path)

    first = learning_store.upsert_student(
        student_id="alice",
        sigaa_user_id="alice.sigaa",
        name="Alice",
        role="student",
        subjects=["CALCULO_I"],
    )
    second = learning_store.upsert_student(
        student_id="alice",
        sigaa_user_id="alice.sigaa",
        name="Alice Silva",
        role="student",
        subjects=["CALCULO_I", "FISICA_I"],
    )

    assert first["profile_id"] == second["profile_id"]
    assert second["name"] == "Alice Silva"
    assert json.loads(second["subjects_json"]) == ["CALCULO_I", "FISICA_I"]
```

- [ ] **Step 2: Run tests and verify RED**

Run: `python -m pytest apps/api/test_learning_store.py -q`

Expected: FAIL with import error or missing `learning_store`.

- [ ] **Step 3: Add config path and minimal SQLite implementation**

In `apps/api/app/config.py`, add:

```python
LEARNING_DB_PATH = _resolve_project_path(
    os.getenv("LEARNING_DB_PATH", str(DATA_DIR / "learning.sqlite3"))
)
LUMIA_VERSION = os.getenv("LUMIA_VERSION", "0.3.0")
```

Create `apps/api/app/services/learning_store.py` using `sqlite3`, `json`, `time`, `uuid`, and `Path`. Implement module-global `_db_path`, `_connect()`, `_row_to_dict()`, `init_learning_store()`, and `upsert_student()`. Schema must include all columns from the design document.

- [ ] **Step 4: Run tests and verify GREEN**

Run: `python -m pytest apps/api/test_learning_store.py -q`

Expected: PASS.

- [ ] **Step 5: Write failing tests for interactions, profiles, and metrics**

Append tests that call:

```python
interaction = learning_store.save_student_interaction(
    student_id="alice",
    profile_id=student["profile_id"],
    chat_id="chat-1",
    question="O que e derivada?",
    answer="Derivada mede taxa de variacao.",
    dok_level=1,
    dok_confidence=0.82,
    theme="Definicao de derivada",
    subject="CALCULO_I",
    model="test-model",
    lumia_version="test-version",
    trace_id="trace-1",
)
```

Assert persisted fields round-trip through `list_student_interactions()`. Add profile and metrics assertions for JSON round-trip.

- [ ] **Step 6: Run tests and verify RED**

Run: `python -m pytest apps/api/test_learning_store.py -q`

Expected: FAIL with missing persistence functions.

- [ ] **Step 7: Implement remaining persistence helpers**

Implement:

```python
def save_student_interaction(...): ...
def list_student_interactions(student_id: str, limit: int = 100) -> list[dict]: ...
def save_student_learning_profile(...): ...
def get_student_learning_profile(student_id: str) -> dict | None: ...
def save_pipeline_metrics(...): ...
```

Clamp `dok_confidence`, validate `dok_level in {1, 2, 3, 4}`, JSON serialize dictionaries with `ensure_ascii=False`, and order interactions by timestamp ascending for analyzer use.

- [ ] **Step 8: Run focused tests**

Run: `python -m pytest apps/api/test_learning_store.py -q`

Expected: PASS.

- [ ] **Step 9: Commit**

Run:

```bash
git add apps/api/app/config.py apps/api/app/services/learning_store.py apps/api/test_learning_store.py
git commit -m "feat: add sqlite learning store"
```

---

### Task 2: DOK Classifier and Prompt Modules

**Files:**
- Create: `apps/api/app/prompts/__init__.py`
- Create: `apps/api/app/prompts/dok.py`
- Create: `apps/api/app/prompts/educational_answer.py`
- Create: `apps/api/app/prompts/analytics.py`
- Create: `apps/api/app/prompts/cognitive_progression.py`
- Create: `apps/api/app/services/dok_service.py`
- Create: `apps/api/test_dok_service.py`
- Modify: `apps/api/app/services/llm_service.py`

**Interfaces:**
- Produces: `DOKClassification(level: int, confidence: float, rationale: str, source: str)`
- Produces: `classify_dok(question: str, subject: str | None = None, client=None) -> DOKClassification`
- Consumes: `llm_service._call_groq`, `llm_service._get_groq_client`, `GROQ_API_KEY`

- [ ] **Step 1: Write failing DOK fallback tests**

Create `apps/api/test_dok_service.py`:

```python
import asyncio

from app.services.dok_service import classify_dok


def classify(text):
    return asyncio.run(classify_dok(text, subject="CALCULO_I"))


def test_dok_level_1_for_recall_definition(monkeypatch):
    monkeypatch.setattr("app.services.dok_service.GROQ_API_KEY", None)
    result = classify("O que e uma derivada?")
    assert result.level == 1
    assert 0.0 <= result.confidence <= 1.0
    assert result.source == "heuristic"


def test_dok_level_2_for_explain_compare(monkeypatch):
    monkeypatch.setattr("app.services.dok_service.GROQ_API_KEY", None)
    assert classify("Explique a diferenca entre limite e derivada").level == 2


def test_dok_level_3_for_justify_analyze(monkeypatch):
    monkeypatch.setattr("app.services.dok_service.GROQ_API_KEY", None)
    assert classify("Justifique por que esta funcao nao e continua").level == 3


def test_dok_level_4_for_design_investigation(monkeypatch):
    monkeypatch.setattr("app.services.dok_service.GROQ_API_KEY", None)
    assert classify("Crie uma investigacao comparando tres metodos numericos").level == 4
```

- [ ] **Step 2: Run tests and verify RED**

Run: `python -m pytest apps/api/test_dok_service.py -q`

Expected: FAIL with missing module.

- [ ] **Step 3: Implement prompt modules and heuristic DOK classifier**

Add `apps/api/app/prompts/dok.py` with `build_dok_messages(question, subject)` returning system/user messages and JSON contract. Add prompt modules for educational answer, analytics, and cognitive progression by moving existing literal prompt text into named helpers/constants.

Implement `dok_service.py` with local normalization and rule ordering DOK 4, then 3, then 2, then 1, defaulting to level 2 at confidence `0.45`.

- [ ] **Step 4: Run DOK tests and verify GREEN**

Run: `python -m pytest apps/api/test_dok_service.py -q`

Expected: PASS.

- [ ] **Step 5: Write failing Groq JSON parsing test**

Append:

```python
class FakeClient:
    pass


def test_dok_uses_groq_json_when_available(monkeypatch):
    async def fake_call(client, messages, temperature=0.1, max_tokens=120):
        return '{"level": 3, "confidence": 0.91, "rationale": "analise"}'

    monkeypatch.setattr("app.services.dok_service.GROQ_API_KEY", "key")
    monkeypatch.setattr("app.services.dok_service._get_groq_client", lambda: FakeClient())
    monkeypatch.setattr("app.services.dok_service._call_groq", fake_call)

    result = asyncio.run(classify_dok("Analise o grafico"))

    assert result.level == 3
    assert result.confidence == 0.91
    assert result.source == "groq"
```

- [ ] **Step 6: Run test and verify RED**

Run: `python -m pytest apps/api/test_dok_service.py::test_dok_uses_groq_json_when_available -q`

Expected: FAIL because Groq path is not implemented.

- [ ] **Step 7: Implement Groq path and prompt extraction in `llm_service.py`**

Implement Groq JSON parsing in `classify_dok()`, with fallback to heuristic on any exception. Refactor `llm_service.py` to import prompt helpers from `app.prompts.educational_answer` and `app.prompts.analytics` while preserving function signatures and outputs.

- [ ] **Step 8: Run focused tests**

Run:

```bash
python -m pytest apps/api/test_dok_service.py apps/api/test_llm_groq_retry.py apps/api/test_analytics_categorization.py -q
```

Expected: PASS.

- [ ] **Step 9: Commit**

Run:

```bash
git add apps/api/app/prompts apps/api/app/services/dok_service.py apps/api/app/services/llm_service.py apps/api/test_dok_service.py
git commit -m "feat: add dok classifier and prompt modules"
```

---

### Task 3: Cognitive Progression Analyzer V1

**Files:**
- Create: `apps/api/app/services/cognitive_progression_service.py`
- Create: `apps/api/test_cognitive_progression_service.py`

**Interfaces:**
- Consumes: interaction dictionaries from `learning_store.list_student_interactions()`
- Produces: `analyze_cognitive_progression(interactions: list[dict]) -> dict`
- Produces: `build_dok_distribution(interactions: list[dict]) -> dict`

- [ ] **Step 1: Write failing analyzer tests**

Create `apps/api/test_cognitive_progression_service.py`:

```python
from app.services.cognitive_progression_service import (
    analyze_cognitive_progression,
    build_dok_distribution,
)


def interaction(level):
    return {"dok_level": level, "dok_confidence": 0.8}


def test_build_dok_distribution_counts_and_percentages():
    distribution = build_dok_distribution([
        interaction(1),
        interaction(2),
        interaction(2),
        interaction(3),
    ])

    assert distribution["total"] == 4
    assert distribution["counts"] == {"1": 1, "2": 2, "3": 1, "4": 0}
    assert distribution["percentages"]["2"] == 50.0


def test_analyzer_reports_dominant_level_and_recent_upward_trend():
    result = analyze_cognitive_progression([
        interaction(1),
        interaction(1),
        interaction(2),
        interaction(3),
        interaction(3),
    ])

    assert result["analysis_version"] == "cognitive_progression_v1"
    assert result["dominant_level"] == 1 or result["dominant_level"] == 3
    assert result["trend"] == "upward"
    assert result["sample_size"] == 5
    assert result["observations"]
```

- [ ] **Step 2: Run tests and verify RED**

Run: `python -m pytest apps/api/test_cognitive_progression_service.py -q`

Expected: FAIL with missing module.

- [ ] **Step 3: Implement analyzer**

Implement deterministic distribution and observations. Trend rules:

- `insufficient_data` when fewer than 3 interactions.
- `upward` when average of last half is at least `0.5` higher than first half.
- `downward` when average of last half is at least `0.5` lower.
- `stable` otherwise.

Dominant level should select the highest count; on ties select the higher DOK level to avoid hiding progression.

- [ ] **Step 4: Run analyzer tests**

Run: `python -m pytest apps/api/test_cognitive_progression_service.py -q`

Expected: PASS.

- [ ] **Step 5: Commit**

Run:

```bash
git add apps/api/app/services/cognitive_progression_service.py apps/api/test_cognitive_progression_service.py
git commit -m "feat: add cognitive progression analyzer"
```

---

### Task 4: SIGAA Student Creation

**Files:**
- Modify: `apps/api/app/main.py`
- Modify: `apps/api/app/services/sigaa_login_service.py`
- Modify: `apps/api/app/schemas.py`
- Create or modify: `apps/api/test_student_login_persistence.py`

**Interfaces:**
- Consumes: `learning_store.upsert_student`
- Produces: Login response includes optional `profile_id: str | None`

- [ ] **Step 1: Write failing login persistence test**

Create `apps/api/test_student_login_persistence.py`:

```python
import subprocess

from app.schemas import SigaaLoginRequest
from app.services import learning_store
from app.services import sigaa_login_service


def test_sigaa_login_creates_student_with_stable_profile_id(monkeypatch, tmp_path):
    learning_store.init_learning_store(tmp_path / "learning.sqlite3")

    def fake_run(cmd, **kwargs):
        return subprocess.CompletedProcess(
            cmd,
            0,
            stdout="USER_NAME:Alice\nUSER_ROLE:student\nCOURSES:CALCULO I\n",
            stderr="",
        )

    monkeypatch.setattr(sigaa_login_service, "DATA_DIR", tmp_path)
    monkeypatch.setattr(sigaa_login_service, "_resolve_node_binary", lambda: "node")
    monkeypatch.setattr(sigaa_login_service.subprocess, "run", fake_run)
    monkeypatch.setattr(sigaa_login_service, "invalidate_user", lambda user_id: None)

    body = SigaaLoginRequest(
        user_id="alice",
        username="alice.sigaa",
        password="secret",
        url="https://sigaa.ufpb.br",
        institution="UFPB",
    )

    first = sigaa_login_service.run_sigaa_login(body, mode="login")
    second = sigaa_login_service.run_sigaa_login(body, mode="login")
    student = learning_store.get_student("alice")

    assert first["profile_id"] == second["profile_id"]
    assert student["student_id"] == "alice"
    assert student["sigaa_user_id"] == "alice.sigaa"
    assert student["name"] == "Alice"
```

- [ ] **Step 2: Run test and verify RED**

Run: `python -m pytest apps/api/test_student_login_persistence.py -q`

Expected: FAIL because `profile_id` is not produced.

- [ ] **Step 3: Integrate student upsert**

In `sigaa_login_service.run_sigaa_login()`, after final enrolled courses are resolved, call:

```python
student = learning_store.upsert_student(
    student_id=body.user_id,
    sigaa_user_id=username,
    name=user_name,
    role=role,
    subjects=courses,
)
```

Return `profile_id=student["profile_id"]`.

In `LoginResponse`, add `profile_id: str | None = None`.

In `main.startup()`, call `learning_store.init_learning_store()`.

In `sigaa_login()`, pass `profile_id=result.get("profile_id")` into `LoginResponse`.

- [ ] **Step 4: Run focused login tests**

Run:

```bash
python -m pytest apps/api/test_student_login_persistence.py -q
```

Expected: PASS.

Run:

```bash
python -m pytest apps/api/test_sigaa_sync_service.py::test_sigaa_login_passes_password_only_in_environment -q
```

Expected: PASS.

- [ ] **Step 5: Commit**

Run:

```bash
git add apps/api/app/main.py apps/api/app/services/sigaa_login_service.py apps/api/app/schemas.py apps/api/test_student_login_persistence.py
git commit -m "feat: create students on sigaa login"
```

---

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

---

### Task 6: Frontend Metadata and Conservative UX Updates

**Files:**
- Modify: `apps/web/src/pages/Chat.tsx`
- Modify: `apps/web/src/pages/Analytics.tsx`

**Interfaces:**
- Consumes: optional `MessageResponse.dok_level`, `dok_confidence`, `theme`, `trace_id`

- [ ] **Step 1: Update TypeScript types and message state**

In `Chat.tsx`, extend `Message`:

```ts
dokLevel?: number;
dokConfidence?: number;
theme?: string;
traceId?: string;
```

Extend `MessageResponse` with the matching snake_case response fields.

- [ ] **Step 2: Display metadata without disrupting chat**

When building `aiMessage`, map:

```ts
dokLevel: messageData.dok_level,
dokConfidence: messageData.dok_confidence,
theme: messageData.theme,
traceId: messageData.trace_id,
```

In assistant messages, add compact badges after sources and before timestamp:

```tsx
{message.type === "ai" && (message.dokLevel || message.traceId) && (
  <div className="mt-3 flex flex-wrap gap-1.5">
    {message.dokLevel && (
      <Badge variant="secondary" className="text-xs">
        DOK {message.dokLevel}
        {typeof message.dokConfidence === "number"
          ? ` (${Math.round(message.dokConfidence * 100)}%)`
          : ""}
      </Badge>
    )}
    {message.theme && (
      <Badge variant="outline" className="text-xs">
        {message.theme}
      </Badge>
    )}
    {message.traceId && (
      <Badge variant="outline" className="text-xs font-mono">
        {message.traceId.slice(0, 8)}
      </Badge>
    )}
  </div>
)}
```

- [ ] **Step 3: Improve responsiveness conservatively**

Keep existing layout, but replace message bubble `max-w-[80%]` with `max-w-[min(42rem,85%)]`, ensure long words break with `break-words`, and make sidebar history scroll independently.

- [ ] **Step 4: Analytics copy/layout cleanup**

In `Analytics.tsx`, update descriptive text to mention DOK only if new API data is later added; do not invent data client-side. Keep build passing and avoid removing charts.

- [ ] **Step 5: Run frontend build**

Run: `npm --prefix apps/web run build`

Expected: PASS.

- [ ] **Step 6: Commit**

Run:

```bash
git add apps/web/src/pages/Chat.tsx apps/web/src/pages/Analytics.tsx
git commit -m "feat: show dok metadata in chat ui"
```

---

### Task 7: Architecture Documentation

**Files:**
- Modify: `docs/architecture/MONOREPO_STRUCTURE.md`
- Create: `docs/architecture/dok_learning_pipeline.md`

**Interfaces:**
- Documents new tables, DOK flow, progression analyzer, and pipeline metrics.

- [ ] **Step 1: Create documentation file**

Create `docs/architecture/dok_learning_pipeline.md` with sections:

```markdown
# DOK Learning Pipeline

## SQLite Persistence

Describe `data/learning.sqlite3` and the four tables.

## SIGAA Login

Describe first-login student creation and stable `profile_id`.

## Chat Pipeline

List trace id, prompt classification, DOK classification, RAG/quick answer, persistence, progression analysis, and metrics.

## Cognitive Progression V1

Describe deterministic distribution, dominant level, trend, and observations.

## Operational Notes

Describe `LEARNING_DB_PATH`, `LUMIA_VERSION`, and the existing ChromaDB analytics relationship.
```

- [ ] **Step 2: Link from architecture index**

Add a bullet to `docs/architecture/MONOREPO_STRUCTURE.md` pointing to `dok_learning_pipeline.md`.

- [ ] **Step 3: Run documentation sanity checks**

Run:

```bash
git diff --check docs/architecture/MONOREPO_STRUCTURE.md docs/architecture/dok_learning_pipeline.md
```

Expected: no output.

- [ ] **Step 4: Commit**

Run:

```bash
git add docs/architecture/MONOREPO_STRUCTURE.md docs/architecture/dok_learning_pipeline.md
git commit -m "docs: document dok learning pipeline"
```

---

### Task 8: Final Verification and Review Fixes

**Files:**
- Modify only files required to fix final verification or review findings.

**Interfaces:**
- Consumes all previous tasks.

- [ ] **Step 1: Run backend focused suite**

Run:

```bash
python -m pytest apps/api/test_learning_store.py apps/api/test_dok_service.py apps/api/test_cognitive_progression_service.py apps/api/test_student_login_persistence.py apps/api/test_chat_learning_pipeline.py apps/api/test_chat_persistence.py apps/api/test_analytics_categorization.py apps/api/test_llm_groq_retry.py -q
```

Expected: PASS.

- [ ] **Step 2: Run known broader backend suite**

Run: `python -m pytest apps/api -q`

Expected: all new tests pass. If the 3 known SIGAA course-name tests still fail with the same underscore-vs-space assertions, record as pre-existing. Any other failure must be fixed.

- [ ] **Step 3: Run Node API tests**

Run: `npm --prefix apps/api test`

Expected: PASS.

- [ ] **Step 4: Run frontend build**

Run: `npm --prefix apps/web run build`

Expected: PASS.

- [ ] **Step 5: Inspect changed files**

Run:

```bash
git status --short
git log --oneline --decorate -8
git diff --stat HEAD~7..HEAD
```

Expected: only intended files plus pre-existing uncommitted `.env.example` and `token_limits.json`.

- [ ] **Step 6: Final commit if fixes were needed**

If fixes were made after Task 7, commit:

```bash
git add <fixed-files>
git commit -m "fix: stabilize dok learning pipeline"
```
