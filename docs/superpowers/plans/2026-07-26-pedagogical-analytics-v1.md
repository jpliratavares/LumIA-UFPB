# Pedagogical Analytics V1 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build the LumIA Pedagogical Analytics V1 module for teachers and admins using only persisted learning evidence, with generic teacher-subject resolution, reproducible pedagogical reports, LLM-generated summaries from structured analytics JSON, and a redesigned `/analytics` user experience.

**Architecture:** The implementation adds a dedicated analytics boundary instead of extending the chat route or the legacy question analytics path. `profile_id` remains the internal student identity; raw RA/SIGAA IDs are only institutional identifiers. Subject access is resolved through a generic canonicalization layer so teacher SIGAA names such as `8103169_-_MODELAGEM_DE_DADOS_-_T02` and student subjects such as `MODELAGEM_DE_DADOS` map to the same `subject_key` without hardcoded teacher or student names.

**Tech Stack:** FastAPI, SQLite, pytest, React, TypeScript, Vite, shadcn/ui, Recharts, lucide-react, existing Groq LLM service.

## Global Constraints

- Do not alter visible user behavior outside `/analytics`.
- Do not change public chat APIs or response shapes.
- Keep `/admin/analytics` available for compatibility.
- Students must not access Pedagogical Analytics.
- Teachers must see only their own disciplines.
- Admin users may see all disciplines.
- All analytics calculations must use persisted data from `students`, `student_interactions`, `student_learning_profiles`, `pipeline_metrics`, and the persisted report cache.
- `LearningAnalyticsService` owns analytics calculations; route handlers only authenticate, validate, call the service, and serialize responses.
- Only `interaction_type = 'academic'` and `learning_eligible = 1` interactions feed analytics and reports.
- Pedagogical reports are derived/cache data; they must be rebuildable from persisted evidence.
- The LLM pedagogical report receives only structured analytics JSON, not current chat state and not raw chat history.
- No production hardcoding of `dorgival.netto`, `lucasllira87`, or any specific discipline. The Dorgival/Modelagem case is a regression fixture only.
- Use test-driven development: write a failing test, run it, implement, rerun it, then commit.
- Do not stage unrelated local files such as `token_limits.json` or `.superpowers/sdd/*`.

---

## File Structure

- Create `apps/api/app/services/subject_resolver.py`
  - Canonicalizes SIGAA and student discipline labels into stable `subject_key` values.
  - Exposes typed subject records used by RBAC, analytics service, and frontend payloads.

- Modify `apps/api/app/services/professor_service.py`
  - Uses `subject_resolver` for subject comparisons.
  - Keeps current professor discovery sources: `professor_subjects.json`, teacher `data/<user>/_enrolled.json`, and teacher subject folders.
  - Returns raw teacher subject refs and canonical subject keys without hardcoded names.

- Modify `apps/api/app/services/learning_store.py`
  - Adds `pedagogical_report_cache`.
  - Adds public read/query helpers for analytics evidence.
  - Adds cache read/write helpers keyed by `profile_id`, `subject_key`, period, analytics version, and source hash.

- Create `apps/api/app/prompts/pedagogical_summary.py`
  - Dedicated prompt for LLM pedagogical reports.
  - Defines prompt version and prompt hash.

- Create `apps/api/app/services/pedagogical_summary_service.py`
  - Calls Groq through the existing LLM client path.
  - Accepts only structured analytics JSON.
  - Returns summary text and provenance metadata.

- Create `apps/api/app/services/learning_analytics_service.py`
  - Owns all Pedagogical Analytics V1 calculations.
  - Resolves teacher/admin scope.
  - Builds dashboard, subject analytics, student lists, and student pedagogical reports.
  - Uses persisted cache and invalidates by evidence hash.

- Create `apps/api/app/routes/analytics.py`
  - New public analytics API under `/analytics`.
  - Applies RBAC through `require_professor_or_admin`.
  - Contains no analytics calculation logic.

- Modify `apps/api/app/main.py`
  - Register `analytics.router`.

- Modify `apps/web/src/lib/api.ts`
  - Add typed helpers for `/analytics` endpoints.

- Replace `apps/web/src/pages/Analytics.tsx`
  - New teacher decision-support interface.
  - Uses `/analytics/*`, not `/admin/analytics`.

- Create `apps/web/src/components/analytics/AnalyticsDashboardCard.tsx`
- Create `apps/web/src/components/analytics/DisciplineSelector.tsx`
- Create `apps/web/src/components/analytics/StudentSelector.tsx`
- Create `apps/web/src/components/analytics/DOKDistribution.tsx`
- Create `apps/web/src/components/analytics/ThemeAnalytics.tsx`
- Create `apps/web/src/components/analytics/ActivityTimeline.tsx`
- Create `apps/web/src/components/analytics/PedagogicalSummary.tsx`
- Create `apps/web/src/components/analytics/AlertsPanel.tsx`
  - Focused visual components for the replaced `/analytics` page.

- Create `apps/api/test_subject_resolver.py`
- Create `apps/api/test_pedagogical_report_cache.py`
- Create `apps/api/test_learning_analytics_service.py`
- Create `apps/api/test_pedagogical_summary_service.py`
- Create `apps/api/test_pedagogical_analytics_routes.py`
  - Backend TDD coverage.

- Modify `docs/superpowers/specs/2026-07-25-pedagogical-analytics-v1-design.md`
- Create `docs/architecture/pedagogical_analytics_v1.md`
  - Update implementation-facing architecture documentation after code is complete.

## Subagent Offices

- Office A, Identity and Scope: Tasks 1 and 2. Owns subject canonicalization, professor scope, and RBAC comparisons.
- Office B, Evidence and Cache: Tasks 3 and 4. Owns SQLite report cache and persisted evidence query helpers.
- Office C, Analytics Core: Tasks 5, 6, and 7. Owns service calculations, LLM summary integration, and cache behavior.
- Office D, API Boundary: Task 8. Owns `/analytics/*` routes and API tests.
- Office E, Frontend Experience: Tasks 9 and 10. Owns typed client and redesigned `/analytics`.
- Office F, Documentation and Verification: Task 11. Owns architecture docs and full validation.

Tasks 1 through 4 define shared contracts and should run before parallel implementation. After Task 4, Offices C and E can work in parallel from the contracts in this plan. Task 8 must wait for Task 5. Task 10 must wait for Task 9 and the API response contracts.

### Task 1: Generic Subject Resolver

**Files:**
- Create: `apps/api/app/services/subject_resolver.py`
- Test: `apps/api/test_subject_resolver.py`

**Interfaces:**
- Produces:
  - `SubjectResolution(raw_subject: str, subject_key: str, display_name: str, sigaa_code: str | None, class_section: str | None)`
  - `canonical_subject_key(raw_subject: str) -> str`
  - `resolve_subject(raw_subject: str) -> SubjectResolution`
  - `same_subject(left: str, right: str) -> bool`
  - `dedupe_subjects(raw_subjects: list[str]) -> list[SubjectResolution]`

- [ ] **Step 1: Write the failing subject resolver tests**

Add `apps/api/test_subject_resolver.py`:

```python
from app.services.subject_resolver import (
    canonical_subject_key,
    dedupe_subjects,
    resolve_subject,
    same_subject,
)


def test_canonical_subject_key_removes_sigaa_code_and_class_suffix():
    assert (
        canonical_subject_key("8103169_-_MODELAGEM_DE_DADOS_-_T02")
        == "MODELAGEM_DE_DADOS"
    )


def test_canonical_subject_key_normalizes_accents_spaces_and_case():
    assert canonical_subject_key(" Matemática Discreta ") == "MATEMATICA_DISCRETA"
    assert canonical_subject_key("ANALISE E PROJETOS DE SISTEMAS") == "ANALISE_E_PROJETOS_DE_SISTEMAS"


def test_resolve_subject_preserves_raw_and_extracts_sigaa_metadata():
    resolved = resolve_subject("8103169_-_MODELAGEM_DE_DADOS_-_T02")

    assert resolved.raw_subject == "8103169_-_MODELAGEM_DE_DADOS_-_T02"
    assert resolved.subject_key == "MODELAGEM_DE_DADOS"
    assert resolved.display_name == "Modelagem De Dados"
    assert resolved.sigaa_code == "8103169"
    assert resolved.class_section == "T02"


def test_same_subject_requires_same_canonical_key_without_substring_matching():
    assert same_subject("8103169_-_MODELAGEM_DE_DADOS_-_T02", "MODELAGEM_DE_DADOS")
    assert not same_subject("MODELAGEM_DE_DADOS", "DADOS")
    assert not same_subject("BANCO_DE_DADOS", "MODELAGEM_DE_DADOS")


def test_dedupe_subjects_keeps_first_raw_reference_for_each_key():
    subjects = dedupe_subjects([
        "8103169_-_MODELAGEM_DE_DADOS_-_T02",
        "MODELAGEM_DE_DADOS",
        "CALCULO I",
    ])

    assert [subject.subject_key for subject in subjects] == [
        "MODELAGEM_DE_DADOS",
        "CALCULO_I",
    ]
    assert subjects[0].raw_subject == "8103169_-_MODELAGEM_DE_DADOS_-_T02"
```

- [ ] **Step 2: Run the resolver tests and verify they fail**

Run: `python -m pytest apps/api/test_subject_resolver.py -q`

Expected: FAIL with `ModuleNotFoundError: No module named 'app.services.subject_resolver'`.

- [ ] **Step 3: Implement the resolver**

Create `apps/api/app/services/subject_resolver.py`:

```python
"""Canonical subject resolution for teacher and student analytics scope."""
from __future__ import annotations

from dataclasses import dataclass
import re
import unicodedata


@dataclass(frozen=True)
class SubjectResolution:
    raw_subject: str
    subject_key: str
    display_name: str
    sigaa_code: str | None
    class_section: str | None


_SIGAA_PREFIX_RE = re.compile(r"^(?P<code>\d+)_-_")
_SIGAA_CLASS_RE = re.compile(r"_-_(?P<section>T\d+)$", re.IGNORECASE)


def _strip_accents(value: str) -> str:
    return "".join(
        char
        for char in unicodedata.normalize("NFKD", value)
        if not unicodedata.combining(char)
    )


def canonical_subject_key(raw_subject: str) -> str:
    value = _strip_accents((raw_subject or "").strip())
    value = value.replace(" - ", "_-_").replace("-", "_")
    value = re.sub(r"\s+", "_", value)
    value = value.upper()
    value = _SIGAA_PREFIX_RE.sub("", value)
    value = _SIGAA_CLASS_RE.sub("", value)
    value = re.sub(r"[^A-Z0-9_]+", "_", value)
    value = re.sub(r"_+", "_", value).strip("_")
    return value


def _display_name(subject_key: str) -> str:
    return " ".join(part.capitalize() for part in subject_key.split("_") if part)


def resolve_subject(raw_subject: str) -> SubjectResolution:
    raw = (raw_subject or "").strip()
    normalized = _strip_accents(raw).replace(" - ", "_-_").replace("-", "_")
    normalized = re.sub(r"\s+", "_", normalized).upper()
    code_match = _SIGAA_PREFIX_RE.search(normalized)
    class_match = _SIGAA_CLASS_RE.search(normalized)
    subject_key = canonical_subject_key(raw)
    return SubjectResolution(
        raw_subject=raw,
        subject_key=subject_key,
        display_name=_display_name(subject_key),
        sigaa_code=code_match.group("code") if code_match else None,
        class_section=class_match.group("section").upper() if class_match else None,
    )


def same_subject(left: str, right: str) -> bool:
    left_key = canonical_subject_key(left)
    right_key = canonical_subject_key(right)
    return bool(left_key and right_key and left_key == right_key)


def dedupe_subjects(raw_subjects: list[str]) -> list[SubjectResolution]:
    resolved: list[SubjectResolution] = []
    seen: set[str] = set()
    for raw_subject in raw_subjects:
        subject = resolve_subject(raw_subject)
        if not subject.subject_key or subject.subject_key in seen:
            continue
        seen.add(subject.subject_key)
        resolved.append(subject)
    return resolved
```

- [ ] **Step 4: Run resolver tests and verify they pass**

Run: `python -m pytest apps/api/test_subject_resolver.py -q`

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add apps/api/app/services/subject_resolver.py apps/api/test_subject_resolver.py
git commit -m "feat: add generic subject resolver"
```

### Task 2: Teacher Scope Uses Canonical Subjects

**Files:**
- Modify: `apps/api/app/services/professor_service.py`
- Test: `apps/api/test_professor_subject_scope.py`

**Interfaces:**
- Consumes from Task 1:
  - `canonical_subject_key(raw_subject: str) -> str`
  - `dedupe_subjects(raw_subjects: list[str]) -> list[SubjectResolution]`
  - `same_subject(left: str, right: str) -> bool`
- Produces:
  - `get_professor_subject_refs(user_id: str) -> list[dict]`
  - Existing `get_professor_subjects(user_id: str) -> list[str]` remains available.
  - Existing `is_professor_of(user_id: str, subject: str | None = None) -> bool` remains available.

- [ ] **Step 1: Write failing tests for generic teacher scope**

Add `apps/api/test_professor_subject_scope.py`:

```python
import json

from app.services import professor_service


def test_professor_scope_resolves_enrolled_sigaa_names_to_student_subject_keys(monkeypatch, tmp_path):
    teacher_dir = tmp_path / "dorgival.netto"
    teacher_dir.mkdir(parents=True)
    (teacher_dir / "_enrolled.json").write_text(
        json.dumps({
            "subjects": [
                "8103169_-_MODELAGEM_DE_DADOS_-_T02",
                "8103151_-_ENGENHARIA_DE_SOFTWARE_-_T01",
            ]
        }),
        encoding="utf-8",
    )
    monkeypatch.setattr(professor_service, "DATA_DIR", tmp_path)
    monkeypatch.setattr(professor_service, "_PROFESSOR_SUBJECTS_CACHE", {})
    monkeypatch.setattr(professor_service, "_PROFESSOR_JSON_PATH", tmp_path / "professor_subjects.json")
    monkeypatch.setattr(professor_service, "PROFESSOR_DEV_IDS", set())

    refs = professor_service.get_professor_subject_refs("dorgival.netto")

    assert [ref["subject_key"] for ref in refs] == [
        "MODELAGEM_DE_DADOS",
        "ENGENHARIA_DE_SOFTWARE",
    ]
    assert refs[0]["raw_subject"] == "8103169_-_MODELAGEM_DE_DADOS_-_T02"
    assert professor_service.is_professor_of("dorgival.netto", "MODELAGEM_DE_DADOS")
    assert not professor_service.is_professor_of("dorgival.netto", "BANCO_DE_DADOS")


def test_professor_scope_uses_json_mapping_with_canonical_comparison(monkeypatch, tmp_path):
    (tmp_path / "professor_subjects.json").write_text(
        json.dumps({"docente.teste": ["8103169_-_MODELAGEM_DE_DADOS_-_T02"]}),
        encoding="utf-8",
    )
    monkeypatch.setattr(professor_service, "DATA_DIR", tmp_path)
    monkeypatch.setattr(professor_service, "_PROFESSOR_SUBJECTS_CACHE", {})
    monkeypatch.setattr(professor_service, "_PROFESSOR_JSON_PATH", tmp_path / "professor_subjects.json")
    monkeypatch.setattr(professor_service, "PROFESSOR_DEV_IDS", set())

    assert professor_service.get_professor_subjects("docente.teste") == [
        "8103169_-_MODELAGEM_DE_DADOS_-_T02"
    ]
    assert professor_service.is_professor_of("docente.teste", "MODELAGEM_DE_DADOS")
```

- [ ] **Step 2: Run tests and verify failure**

Run: `python -m pytest apps/api/test_professor_subject_scope.py -q`

Expected: FAIL with `AttributeError: module 'app.services.professor_service' has no attribute 'get_professor_subject_refs'` or canonical comparison failure.

- [ ] **Step 3: Implement canonical teacher refs**

Modify `apps/api/app/services/professor_service.py`:

```python
from app.services.subject_resolver import dedupe_subjects, same_subject
```

Add `_list_subjects_from_enrolled_json` before `_list_subjects_from_user_dir`:

```python
def _list_subjects_from_enrolled_json(user_id: str) -> List[str]:
    enrolled_path = DATA_DIR / user_id / "_enrolled.json"
    if not enrolled_path.exists():
        return []
    try:
        data = json.loads(enrolled_path.read_text(encoding="utf-8"))
    except Exception as exc:
        logger.warning("Falha ao carregar _enrolled.json de professor %s: %s", user_id, exc)
        return []
    subjects = data.get("subjects", [])
    if not isinstance(subjects, list):
        return []
    return [str(subject) for subject in subjects if str(subject).strip()]
```

Update `get_professor_subjects` so mapped JSON is first, `_enrolled.json` second, directory folders third:

```python
def get_professor_subjects(user_id: str) -> List[str]:
    """Retorna a lista bruta de materias que o professor ministra."""
    uid = (user_id or "").lower().strip()
    if uid in PROFESSOR_DEV_IDS:
        return []

    mapping = _load_professor_subjects()
    mapped = mapping.get(uid, [])
    if mapped:
        return mapped

    enrolled = _list_subjects_from_enrolled_json(uid)
    if enrolled:
        return enrolled

    return _list_subjects_from_user_dir(uid)
```

Add:

```python
def get_professor_subject_refs(user_id: str) -> list[dict]:
    """Retorna materias do professor com chave canonica para analytics."""
    return [
        {
            "raw_subject": subject.raw_subject,
            "subject_key": subject.subject_key,
            "display_name": subject.display_name,
            "sigaa_code": subject.sigaa_code,
            "class_section": subject.class_section,
        }
        for subject in dedupe_subjects(get_professor_subjects(user_id))
    ]
```

Update the subject branch in `is_professor_of`:

```python
    if subject is None:
        return True
    return any(same_subject(raw_subject, subject) for raw_subject in subjects)
```

- [ ] **Step 4: Run focused tests**

Run:

```bash
python -m pytest apps/api/test_subject_resolver.py apps/api/test_professor_subject_scope.py apps/api/test_security_permissions.py -q
```

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add apps/api/app/services/professor_service.py apps/api/test_professor_subject_scope.py
git commit -m "feat: resolve teacher subject scope canonically"
```

### Task 3: Persisted Pedagogical Report Cache

**Files:**
- Modify: `apps/api/app/services/learning_store.py`
- Test: `apps/api/test_pedagogical_report_cache.py`

**Interfaces:**
- Produces:
  - `save_pedagogical_report_cache(profile_id: str, student_id: str, subject_key: str, display_name: str, period_start: float | None, period_end: float | None, analytics_version: str, source_interaction_count: int, source_interaction_hash: str, report: dict, summary_text: str | None, summary_model: str | None, summary_prompt_version: str | None, summary_prompt_hash: str | None, trace_id: str | None, status: str, error_message: str | None = None) -> dict`
  - `get_pedagogical_report_cache(profile_id: str, subject_key: str, period_start: float | None, period_end: float | None, analytics_version: str, source_interaction_hash: str) -> dict | None`
  - `list_students_with_academic_evidence() -> list[dict]`
  - `list_academic_interactions(limit: int | None = None) -> list[dict]`
  - `list_academic_interactions_by_profile_id(profile_id: str, limit: int | None = None)` already exists and must remain.

- [ ] **Step 1: Write failing cache tests**

Add `apps/api/test_pedagogical_report_cache.py`:

```python
import json
import sqlite3

from app.services import learning_store


def _student(tmp_path):
    learning_store.init_learning_store(tmp_path / "learning.sqlite3")
    return learning_store.upsert_student(
        student_id="lucasllira87",
        sigaa_user_id="lucasllira87",
        name="Lucas",
        role="student",
        subjects=["MODELAGEM_DE_DADOS"],
    )


def test_report_cache_table_is_created_with_foreign_key(tmp_path):
    db_path = tmp_path / "learning.sqlite3"
    learning_store.init_learning_store(db_path)

    with sqlite3.connect(db_path) as connection:
        tables = {
            row[0]
            for row in connection.execute("select name from sqlite_master where type = 'table'")
        }
        fks = connection.execute("PRAGMA foreign_key_list(pedagogical_report_cache)").fetchall()

    assert "pedagogical_report_cache" in tables
    assert any(row[2] == "students" for row in fks)


def test_report_cache_round_trips_by_evidence_hash(tmp_path):
    student = _student(tmp_path)

    saved = learning_store.save_pedagogical_report_cache(
        profile_id=student["profile_id"],
        student_id=student["student_id"],
        subject_key="MODELAGEM_DE_DADOS",
        display_name="Modelagem De Dados",
        period_start=100.0,
        period_end=200.0,
        analytics_version="pedagogical_analytics_v1",
        source_interaction_count=2,
        source_interaction_hash="hash-a",
        report={"dok_distribution": {"1": 1, "2": 1}},
        summary_text="Aluno apresenta progresso em aplicacao.",
        summary_model="test-model",
        summary_prompt_version="pedagogical_summary_prompt_v1",
        summary_prompt_hash="prompt-hash",
        trace_id="trace-report",
        status="success",
    )
    cached = learning_store.get_pedagogical_report_cache(
        profile_id=student["profile_id"],
        subject_key="MODELAGEM_DE_DADOS",
        period_start=100.0,
        period_end=200.0,
        analytics_version="pedagogical_analytics_v1",
        source_interaction_hash="hash-a",
    )

    assert cached["report_id"] == saved["report_id"]
    assert json.loads(cached["report_json"])["dok_distribution"] == {"1": 1, "2": 1}
    assert cached["summary_text"] == "Aluno apresenta progresso em aplicacao."


def test_report_cache_rejects_orphan_profile(tmp_path):
    learning_store.init_learning_store(tmp_path / "learning.sqlite3")

    try:
        learning_store.save_pedagogical_report_cache(
            profile_id="missing-profile",
            student_id="missing-student",
            subject_key="MODELAGEM_DE_DADOS",
            display_name="Modelagem De Dados",
            period_start=None,
            period_end=None,
            analytics_version="pedagogical_analytics_v1",
            source_interaction_count=0,
            source_interaction_hash="empty",
            report={},
            summary_text=None,
            summary_model=None,
            summary_prompt_version=None,
            summary_prompt_hash=None,
            trace_id=None,
            status="success",
        )
    except sqlite3.IntegrityError:
        return

    raise AssertionError("expected FK violation for orphan report cache row")
```

- [ ] **Step 2: Run cache tests and verify failure**

Run: `python -m pytest apps/api/test_pedagogical_report_cache.py -q`

Expected: FAIL because `pedagogical_report_cache` and helpers do not exist.

- [ ] **Step 3: Add schema and cache helpers**

Modify `apps/api/app/services/learning_store.py`:

```python
_LEARNING_TABLES = (
    "students",
    "student_interactions",
    "student_learning_profiles",
    "pipeline_metrics",
    "pedagogical_report_cache",
)
```

Add to `_create_current_tables`:

```sql
CREATE TABLE IF NOT EXISTS pedagogical_report_cache (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    report_id TEXT NOT NULL UNIQUE,
    profile_id TEXT NOT NULL REFERENCES students(profile_id),
    student_id TEXT NOT NULL,
    subject_key TEXT NOT NULL,
    display_name TEXT NOT NULL,
    period_start REAL,
    period_end REAL,
    analytics_version TEXT NOT NULL,
    source_interaction_count INTEGER NOT NULL CHECK (source_interaction_count >= 0),
    source_interaction_hash TEXT NOT NULL,
    report_json TEXT NOT NULL,
    summary_text TEXT,
    summary_model TEXT,
    summary_prompt_version TEXT,
    summary_prompt_hash TEXT,
    trace_id TEXT,
    status TEXT NOT NULL CHECK (status IN ('success', 'llm_error', 'error')),
    error_message TEXT,
    generated_at REAL NOT NULL,
    FOREIGN KEY(profile_id, student_id) REFERENCES students(profile_id, student_id),
    UNIQUE(profile_id, subject_key, period_start, period_end, analytics_version, source_interaction_hash)
)
```

Add indexes:

```sql
CREATE INDEX IF NOT EXISTS idx_pedagogical_report_profile_subject
ON pedagogical_report_cache(profile_id, subject_key, generated_at)
```

```sql
CREATE INDEX IF NOT EXISTS idx_pedagogical_report_subject_generated
ON pedagogical_report_cache(subject_key, generated_at)
```

Add `_is_current_schema` checks for the table and indexes.

Add helper functions at the end of `learning_store.py`:

```python
def list_academic_interactions(limit: int | None = None) -> list[dict]:
    effective_limit = -1 if limit is None else max(0, limit)
    with _connect() as connection:
        rows = connection.execute(
            """
            SELECT *
            FROM student_interactions
            WHERE interaction_type = 'academic'
              AND learning_eligible = 1
            ORDER BY timestamp ASC, id ASC
            LIMIT ?
            """,
            (effective_limit,),
        ).fetchall()
        return [dict(row) for row in rows]


def list_students_with_academic_evidence() -> list[dict]:
    with _connect() as connection:
        rows = connection.execute(
            """
            SELECT DISTINCT students.*
            FROM students
            JOIN student_interactions
              ON student_interactions.profile_id = students.profile_id
             AND student_interactions.student_id = students.student_id
            WHERE student_interactions.interaction_type = 'academic'
              AND student_interactions.learning_eligible = 1
            ORDER BY students.name, students.student_id
            """
        ).fetchall()
        return [dict(row) for row in rows]


def save_pedagogical_report_cache(
    profile_id: str,
    student_id: str,
    subject_key: str,
    display_name: str,
    period_start: float | None,
    period_end: float | None,
    analytics_version: str,
    source_interaction_count: int,
    source_interaction_hash: str,
    report: dict,
    summary_text: str | None,
    summary_model: str | None,
    summary_prompt_version: str | None,
    summary_prompt_hash: str | None,
    trace_id: str | None,
    status: str,
    error_message: str | None = None,
) -> dict:
    now = time.time()
    report_id = str(uuid.uuid4())
    with _connect() as connection:
        connection.execute(
            """
            INSERT INTO pedagogical_report_cache
                (report_id, profile_id, student_id, subject_key, display_name,
                 period_start, period_end, analytics_version, source_interaction_count,
                 source_interaction_hash, report_json, summary_text, summary_model,
                 summary_prompt_version, summary_prompt_hash, trace_id, status,
                 error_message, generated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(profile_id, subject_key, period_start, period_end, analytics_version, source_interaction_hash)
            DO UPDATE SET
                report_json = excluded.report_json,
                summary_text = excluded.summary_text,
                summary_model = excluded.summary_model,
                summary_prompt_version = excluded.summary_prompt_version,
                summary_prompt_hash = excluded.summary_prompt_hash,
                trace_id = excluded.trace_id,
                status = excluded.status,
                error_message = excluded.error_message,
                generated_at = excluded.generated_at
            """,
            (
                report_id, profile_id, student_id, subject_key, display_name,
                period_start, period_end, analytics_version, source_interaction_count,
                source_interaction_hash, _json(report), summary_text, summary_model,
                summary_prompt_version, summary_prompt_hash, trace_id, status,
                error_message, now,
            ),
        )
        return _row_to_dict(
            connection.execute(
                """
                SELECT *
                FROM pedagogical_report_cache
                WHERE profile_id = ?
                  AND subject_key = ?
                  AND period_start IS ?
                  AND period_end IS ?
                  AND analytics_version = ?
                  AND source_interaction_hash = ?
                """,
                (profile_id, subject_key, period_start, period_end, analytics_version, source_interaction_hash),
            ).fetchone()
        )


def get_pedagogical_report_cache(
    profile_id: str,
    subject_key: str,
    period_start: float | None,
    period_end: float | None,
    analytics_version: str,
    source_interaction_hash: str,
) -> dict | None:
    with _connect() as connection:
        return _row_to_dict(
            connection.execute(
                """
                SELECT *
                FROM pedagogical_report_cache
                WHERE profile_id = ?
                  AND subject_key = ?
                  AND period_start IS ?
                  AND period_end IS ?
                  AND analytics_version = ?
                  AND source_interaction_hash = ?
                ORDER BY generated_at DESC
                LIMIT 1
                """,
                (profile_id, subject_key, period_start, period_end, analytics_version, source_interaction_hash),
            ).fetchone()
        )
```

- [ ] **Step 4: Run cache and existing learning-store tests**

Run:

```bash
python -m pytest apps/api/test_pedagogical_report_cache.py apps/api/test_learning_store.py apps/api/test_chat_learning_pipeline.py -q
```

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add apps/api/app/services/learning_store.py apps/api/test_pedagogical_report_cache.py
git commit -m "feat: persist pedagogical report cache"
```

### Task 4: Analytics Evidence Queries and Hashing

**Files:**
- Modify: `apps/api/app/services/learning_store.py`
- Test: `apps/api/test_learning_analytics_evidence.py`

**Interfaces:**
- Consumes from Task 1:
  - `canonical_subject_key(raw_subject: str) -> str`
- Produces:
  - `build_interaction_evidence_hash(interactions: list[dict]) -> str`
  - `list_academic_interactions_for_profiles(profile_ids: list[str], limit: int | None = None) -> list[dict]`

- [ ] **Step 1: Write failing evidence tests**

Add `apps/api/test_learning_analytics_evidence.py`:

```python
from app.services import learning_store


def test_academic_evidence_query_excludes_operational_interactions(tmp_path):
    learning_store.init_learning_store(tmp_path / "learning.sqlite3")
    student = learning_store.upsert_student("alice", "alice", "Alice", "student", ["CALCULO_I"])
    learning_store.save_student_interaction(
        student_id="alice",
        profile_id=student["profile_id"],
        chat_id="chat",
        question="Oi",
        answer="Ola",
        dok_level=1,
        dok_confidence=0.2,
        theme=None,
        subject="CALCULO_I",
        model="test",
        lumia_version="test",
        trace_id="trace-op",
        interaction_type="operational",
        interaction_type_confidence=0.9,
        interaction_type_reason="greeting",
        learning_eligible=False,
    )
    learning_store.save_student_interaction(
        student_id="alice",
        profile_id=student["profile_id"],
        chat_id="chat",
        question="O que e entidade em modelagem de dados?",
        answer="Uma entidade representa...",
        dok_level=1,
        dok_confidence=0.8,
        theme="Entidades",
        subject="MODELAGEM_DE_DADOS",
        model="test",
        lumia_version="test",
        trace_id="trace-ac",
        interaction_type="academic",
        learning_eligible=True,
    )

    rows = learning_store.list_academic_interactions_for_profiles([student["profile_id"]])

    assert len(rows) == 1
    assert rows[0]["trace_id"] == "trace-ac"


def test_interaction_evidence_hash_changes_when_dok_or_interaction_changes():
    base = [{
        "interaction_id": "a",
        "profile_id": "p",
        "subject": "MODELAGEM_DE_DADOS",
        "dok_level": 1,
        "dok_confidence": 0.8,
        "dok_source": "test",
        "timestamp": 1.0,
        "theme": "Entidades",
    }]
    changed = [dict(base[0], dok_level=2)]

    assert learning_store.build_interaction_evidence_hash(base)
    assert learning_store.build_interaction_evidence_hash(base) != learning_store.build_interaction_evidence_hash(changed)
```

- [ ] **Step 2: Run evidence tests and verify failure**

Run: `python -m pytest apps/api/test_learning_analytics_evidence.py -q`

Expected: FAIL because the new helpers do not exist.

- [ ] **Step 3: Implement evidence helpers**

Add to `learning_store.py`:

```python
def list_academic_interactions_for_profiles(
    profile_ids: list[str],
    limit: int | None = None,
) -> list[dict]:
    if not profile_ids:
        return []
    effective_limit = -1 if limit is None else max(0, limit)
    placeholders = ",".join("?" for _ in profile_ids)
    with _connect() as connection:
        rows = connection.execute(
            f"""
            SELECT *
            FROM student_interactions
            WHERE profile_id IN ({placeholders})
              AND interaction_type = 'academic'
              AND learning_eligible = 1
            ORDER BY timestamp ASC, id ASC
            LIMIT ?
            """,
            (*profile_ids, effective_limit),
        ).fetchall()
        return [dict(row) for row in rows]


def build_interaction_evidence_hash(interactions: list[dict]) -> str:
    source_rows = [
        {
            "interaction_id": interaction.get("interaction_id"),
            "profile_id": interaction.get("profile_id"),
            "subject": interaction.get("subject"),
            "dok_level": interaction.get("dok_level"),
            "dok_confidence": interaction.get("dok_confidence"),
            "dok_source": interaction.get("dok_source"),
            "timestamp": interaction.get("timestamp"),
            "theme": interaction.get("theme"),
        }
        for interaction in sorted(
            interactions,
            key=lambda item: (
                item.get("timestamp") or 0,
                item.get("interaction_id") or "",
            ),
        )
    ]
    payload = json.dumps(source_rows, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()
```

- [ ] **Step 4: Run evidence tests**

Run:

```bash
python -m pytest apps/api/test_learning_analytics_evidence.py apps/api/test_learning_store.py -q
```

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add apps/api/app/services/learning_store.py apps/api/test_learning_analytics_evidence.py
git commit -m "feat: expose persisted analytics evidence queries"
```

### Task 5: LearningAnalyticsService Aggregations

**Files:**
- Create: `apps/api/app/services/learning_analytics_service.py`
- Test: `apps/api/test_learning_analytics_service.py`

**Interfaces:**
- Consumes:
  - `professor_service.get_professor_subject_refs(user_id: str) -> list[dict]`
  - `subject_resolver.resolve_subject(raw_subject: str) -> SubjectResolution`
  - `learning_store.list_students_with_academic_evidence() -> list[dict]`
  - `learning_store.list_academic_interactions_for_profiles(profile_ids: list[str], limit: int | None = None) -> list[dict]`
  - `learning_store.list_academic_interactions_by_profile_id(profile_id: str, limit: int | None = None) -> list[dict]`
  - `learning_store.build_interaction_evidence_hash(interactions: list[dict]) -> str`
- Produces:
  - `ANALYTICS_VERSION = "pedagogical_analytics_v1"`
  - `LearningAnalyticsService`
  - `LearningAnalyticsService.get_authorized_subjects(user_id: str) -> list[dict]`
  - `LearningAnalyticsService.build_dashboard(user_id: str, period_days: int = 30) -> dict`
  - `LearningAnalyticsService.build_subject_analytics(user_id: str, subject_key: str, period_days: int = 30) -> dict`
  - `LearningAnalyticsService.list_subject_students(user_id: str, subject_key: str, period_days: int = 30) -> list[dict]`
  - `LearningAnalyticsService.build_student_report_data(user_id: str, subject_key: str, profile_id: str, period_days: int = 30) -> dict`

- [ ] **Step 1: Write failing aggregation tests**

Add `apps/api/test_learning_analytics_service.py`:

```python
import json

from app.services import learning_store
from app.services.learning_analytics_service import LearningAnalyticsService


def _seed_student(student_id, name, subject, dok_rows):
    student = learning_store.upsert_student(student_id, student_id, name, "student", [subject])
    for index, row in enumerate(dok_rows):
        learning_store.save_student_interaction(
            student_id=student_id,
            profile_id=student["profile_id"],
            chat_id="chat",
            question=row["question"],
            answer="Resposta",
            dok_level=row["dok"],
            dok_confidence=row["confidence"],
            theme=row["theme"],
            subject=subject,
            model="test-model",
            lumia_version="test-version",
            trace_id=f"{student_id}-{index}",
            timestamp=1000.0 + index,
            interaction_type="academic",
            learning_eligible=True,
        )
    return student


def test_dashboard_uses_teacher_canonical_subject_scope(monkeypatch, tmp_path):
    learning_store.init_learning_store(tmp_path / "learning.sqlite3")
    _seed_student(
        "lucasllira87",
        "Lucas",
        "MODELAGEM_DE_DADOS",
        [{"question": "O que e entidade?", "dok": 1, "confidence": 0.8, "theme": "Entidades"}],
    )
    _seed_student(
        "ana",
        "Ana",
        "BANCO_DE_DADOS",
        [{"question": "O que e SQL?", "dok": 1, "confidence": 0.8, "theme": "SQL"}],
    )
    monkeypatch.setattr(
        "app.services.professor_service.get_professor_subject_refs",
        lambda user_id: [{
            "raw_subject": "8103169_-_MODELAGEM_DE_DADOS_-_T02",
            "subject_key": "MODELAGEM_DE_DADOS",
            "display_name": "Modelagem De Dados",
            "sigaa_code": "8103169",
            "class_section": "T02",
        }],
    )
    monkeypatch.setattr("app.services.professor_service.PROFESSOR_DEV_IDS", set())

    dashboard = LearningAnalyticsService().build_dashboard("dorgival.netto", period_days=30)

    assert [subject["subject_key"] for subject in dashboard["subjects"]] == ["MODELAGEM_DE_DADOS"]
    assert dashboard["totals"]["academic_interactions"] == 1
    assert dashboard["totals"]["students"] == 1


def test_student_report_data_is_derived_from_persisted_academic_history(monkeypatch, tmp_path):
    learning_store.init_learning_store(tmp_path / "learning.sqlite3")
    student = _seed_student(
        "lucasllira87",
        "Lucas",
        "MODELAGEM_DE_DADOS",
        [
            {"question": "O que e entidade?", "dok": 1, "confidence": 0.8, "theme": "Entidades"},
            {"question": "Modele um relacionamento N para N", "dok": 3, "confidence": 0.7, "theme": "Relacionamentos"},
        ],
    )
    monkeypatch.setattr(
        "app.services.professor_service.get_professor_subject_refs",
        lambda user_id: [{"raw_subject": "MODELAGEM_DE_DADOS", "subject_key": "MODELAGEM_DE_DADOS", "display_name": "Modelagem De Dados", "sigaa_code": None, "class_section": None}],
    )

    report = LearningAnalyticsService().build_student_report_data(
        "dorgival.netto",
        "MODELAGEM_DE_DADOS",
        student["profile_id"],
        period_days=30,
    )

    assert report["student"]["profile_id"] == student["profile_id"]
    assert report["subject"]["subject_key"] == "MODELAGEM_DE_DADOS"
    assert report["evidence"]["source_interaction_count"] == 2
    assert report["dok_distribution"] == {"1": 1, "2": 0, "3": 1, "4": 0}
    assert report["dok_trend"][-1]["dok_level"] == 3
    assert report["themes"][0]["theme"] in {"Entidades", "Relacionamentos"}
    assert report["cognitive_profile"]["total_interactions"] == 2
    assert report["alerts"]


def test_student_report_rejects_subject_outside_teacher_scope(monkeypatch, tmp_path):
    learning_store.init_learning_store(tmp_path / "learning.sqlite3")
    student = _seed_student(
        "ana",
        "Ana",
        "BANCO_DE_DADOS",
        [{"question": "O que e SQL?", "dok": 1, "confidence": 0.8, "theme": "SQL"}],
    )
    monkeypatch.setattr(
        "app.services.professor_service.get_professor_subject_refs",
        lambda user_id: [{"raw_subject": "MODELAGEM_DE_DADOS", "subject_key": "MODELAGEM_DE_DADOS", "display_name": "Modelagem De Dados", "sigaa_code": None, "class_section": None}],
    )

    try:
        LearningAnalyticsService().build_student_report_data(
            "dorgival.netto",
            "BANCO_DE_DADOS",
            student["profile_id"],
        )
    except PermissionError:
        return

    raise AssertionError("expected PermissionError for unauthorized subject")
```

- [ ] **Step 2: Run aggregation tests and verify failure**

Run: `python -m pytest apps/api/test_learning_analytics_service.py -q`

Expected: FAIL because `learning_analytics_service.py` does not exist.

- [ ] **Step 3: Implement service skeleton and deterministic aggregations**

Create `apps/api/app/services/learning_analytics_service.py`:

```python
"""Pedagogical Analytics V1 calculations from persisted learning evidence."""
from __future__ import annotations

from collections import Counter, defaultdict
import json
import time
import uuid

from app.config import ADMIN_USER
from app.services import learning_store
from app.services import professor_service
from app.services.subject_resolver import resolve_subject, same_subject


ANALYTICS_VERSION = "pedagogical_analytics_v1"
VALID_PERIODS = {7, 30, 90}


class LearningAnalyticsService:
    def _period_bounds(self, period_days: int) -> tuple[float, float]:
        days = period_days if period_days in VALID_PERIODS else 30
        period_end = time.time()
        return period_end - (days * 86400), period_end

    def _is_admin(self, user_id: str) -> bool:
        return user_id == "admin" or user_id.lower() == (ADMIN_USER or "").lower()

    def get_authorized_subjects(self, user_id: str) -> list[dict]:
        if self._is_admin(user_id):
            subjects = []
            for interaction in learning_store.list_academic_interactions(limit=None):
                resolved = resolve_subject(interaction.get("subject") or "")
                if resolved.subject_key:
                    subjects.append(resolved.raw_subject)
            return [
                {
                    "raw_subject": subject.raw_subject,
                    "subject_key": subject.subject_key,
                    "display_name": subject.display_name,
                    "sigaa_code": subject.sigaa_code,
                    "class_section": subject.class_section,
                }
                for subject in {resolve_subject(raw).subject_key: resolve_subject(raw) for raw in subjects}.values()
            ]
        return professor_service.get_professor_subject_refs(user_id)

    def _require_subject(self, user_id: str, subject_key: str) -> dict:
        requested = resolve_subject(subject_key)
        for subject in self.get_authorized_subjects(user_id):
            if same_subject(subject["subject_key"], requested.subject_key):
                return subject
        raise PermissionError("Sem acesso a esta materia")

    def _subject_interactions(self, subject_key: str, period_days: int) -> list[dict]:
        period_start, period_end = self._period_bounds(period_days)
        rows = []
        for interaction in learning_store.list_academic_interactions(limit=None):
            if not same_subject(interaction.get("subject") or "", subject_key):
                continue
            timestamp = float(interaction.get("timestamp") or 0)
            if period_start <= timestamp <= period_end:
                rows.append(interaction)
        return rows

    def _student_rows_by_profile(self) -> dict[str, dict]:
        return {
            student["profile_id"]: student
            for student in learning_store.list_students_with_academic_evidence()
        }

    def build_dashboard(self, user_id: str, period_days: int = 30) -> dict:
        subjects = self.get_authorized_subjects(user_id)
        subject_summaries = []
        total_interactions = 0
        profile_ids: set[str] = set()
        for subject in subjects:
            interactions = self._subject_interactions(subject["subject_key"], period_days)
            total_interactions += len(interactions)
            profile_ids.update(interaction["profile_id"] for interaction in interactions)
            subject_summaries.append(self._subject_summary(subject, interactions))
        return {
            "analytics_version": ANALYTICS_VERSION,
            "period_days": period_days if period_days in VALID_PERIODS else 30,
            "totals": {
                "subjects": len(subject_summaries),
                "students": len(profile_ids),
                "academic_interactions": total_interactions,
            },
            "subjects": subject_summaries,
            "generated_at": time.time(),
        }

    def _subject_summary(self, subject: dict, interactions: list[dict]) -> dict:
        dok_counts = self._dok_distribution(interactions)
        profiles = {interaction["profile_id"] for interaction in interactions}
        themes = self._themes(interactions)[:5]
        return {
            "raw_subject": subject["raw_subject"],
            "subject_key": subject["subject_key"],
            "display_name": subject["display_name"],
            "academic_interactions": len(interactions),
            "students": len(profiles),
            "dok_distribution": dok_counts,
            "dominant_themes": themes,
            "last_interaction_at": max((row["timestamp"] for row in interactions), default=None),
        }

    def build_subject_analytics(self, user_id: str, subject_key: str, period_days: int = 30) -> dict:
        subject = self._require_subject(user_id, subject_key)
        interactions = self._subject_interactions(subject["subject_key"], period_days)
        return {
            "analytics_version": ANALYTICS_VERSION,
            "subject": subject,
            "period_days": period_days if period_days in VALID_PERIODS else 30,
            "academic_interactions": len(interactions),
            "students": len({row["profile_id"] for row in interactions}),
            "dok_distribution": self._dok_distribution(interactions),
            "themes": self._themes(interactions),
            "activity": self._activity(interactions),
            "generated_at": time.time(),
        }

    def list_subject_students(self, user_id: str, subject_key: str, period_days: int = 30) -> list[dict]:
        subject = self._require_subject(user_id, subject_key)
        interactions = self._subject_interactions(subject["subject_key"], period_days)
        students = self._student_rows_by_profile()
        by_profile: dict[str, list[dict]] = defaultdict(list)
        for interaction in interactions:
            by_profile[interaction["profile_id"]].append(interaction)
        result = []
        for profile_id, profile_interactions in by_profile.items():
            student = students.get(profile_id)
            if not student:
                continue
            result.append({
                "profile_id": profile_id,
                "student_id": student["student_id"],
                "name": student["name"],
                "academic_interactions": len(profile_interactions),
                "dok_distribution": self._dok_distribution(profile_interactions),
                "last_interaction_at": max(row["timestamp"] for row in profile_interactions),
            })
        return sorted(result, key=lambda item: (item["name"], item["student_id"]))

    def build_student_report_data(
        self,
        user_id: str,
        subject_key: str,
        profile_id: str,
        period_days: int = 30,
    ) -> dict:
        subject = self._require_subject(user_id, subject_key)
        student = learning_store.get_student_by_profile_id(profile_id)
        if student is None:
            raise LookupError("Estudante nao encontrado")
        interactions = [
            row
            for row in self._subject_interactions(subject["subject_key"], period_days)
            if row["profile_id"] == profile_id
        ]
        if not interactions:
            raise LookupError("Sem evidencias academicas para este estudante nesta materia")
        source_hash = learning_store.build_interaction_evidence_hash(interactions)
        return {
            "report_trace_id": str(uuid.uuid4()),
            "analytics_version": ANALYTICS_VERSION,
            "student": {
                "profile_id": student["profile_id"],
                "student_id": student["student_id"],
                "name": student["name"],
            },
            "subject": subject,
            "period_days": period_days if period_days in VALID_PERIODS else 30,
            "evidence": {
                "source_interaction_count": len(interactions),
                "source_interaction_hash": source_hash,
                "period_start": min(row["timestamp"] for row in interactions),
                "period_end": max(row["timestamp"] for row in interactions),
            },
            "dok_distribution": self._dok_distribution(interactions),
            "dok_trend": self._dok_trend(interactions),
            "themes": self._themes(interactions),
            "activity": self._activity(interactions),
            "cognitive_profile": self._cognitive_profile(interactions),
            "alerts": self._alerts(interactions),
        }

    def _dok_distribution(self, interactions: list[dict]) -> dict:
        counts = Counter(str(row["dok_level"]) for row in interactions)
        return {str(level): counts.get(str(level), 0) for level in range(1, 5)}

    def _dok_trend(self, interactions: list[dict]) -> list[dict]:
        return [
            {
                "interaction_id": row["interaction_id"],
                "timestamp": row["timestamp"],
                "dok_level": row["dok_level"],
                "dok_confidence": row["dok_confidence"],
                "theme": row.get("theme"),
            }
            for row in sorted(interactions, key=lambda item: (item["timestamp"], item["id"]))
        ]

    def _themes(self, interactions: list[dict]) -> list[dict]:
        grouped: dict[str, list[dict]] = defaultdict(list)
        for row in interactions:
            grouped[row.get("theme") or "Sem tema"].append(row)
        return sorted(
            [
                {
                    "theme": theme,
                    "count": len(rows),
                    "average_dok": round(sum(row["dok_level"] for row in rows) / len(rows), 2),
                    "average_confidence": round(sum(row["dok_confidence"] for row in rows) / len(rows), 3),
                }
                for theme, rows in grouped.items()
            ],
            key=lambda item: (-item["count"], item["theme"]),
        )

    def _activity(self, interactions: list[dict]) -> list[dict]:
        by_day: dict[str, list[dict]] = defaultdict(list)
        for row in interactions:
            day = time.strftime("%Y-%m-%d", time.localtime(float(row["timestamp"])))
            by_day[day].append(row)
        return [
            {"date": day, "academic_interactions": len(rows)}
            for day, rows in sorted(by_day.items())
        ]

    def _cognitive_profile(self, interactions: list[dict]) -> dict:
        total = len(interactions)
        average_dok = round(sum(row["dok_level"] for row in interactions) / total, 2) if total else 0
        high_dok = sum(1 for row in interactions if row["dok_level"] >= 3)
        low_dok = sum(1 for row in interactions if row["dok_level"] <= 1)
        return {
            "total_interactions": total,
            "average_dok": average_dok,
            "high_dok_ratio": round(high_dok / total, 3) if total else 0,
            "low_dok_ratio": round(low_dok / total, 3) if total else 0,
        }

    def _alerts(self, interactions: list[dict]) -> list[dict]:
        alerts = []
        distribution = self._dok_distribution(interactions)
        if int(distribution["1"]) > 0 and int(distribution["3"]) + int(distribution["4"]) > 0:
            alerts.append({
                "type": "mixed_dok_pattern",
                "severity": "medium",
                "message": "Historico combina duvidas de recuperacao direta com tarefas de maior complexidade.",
            })
        if any(float(row["dok_confidence"]) < 0.5 for row in interactions):
            alerts.append({
                "type": "low_classification_confidence",
                "severity": "low",
                "message": "Parte das evidencias possui baixa confianca de classificacao DOK.",
            })
        return alerts
```

- [ ] **Step 4: Run aggregation tests**

Run:

```bash
python -m pytest apps/api/test_learning_analytics_service.py apps/api/test_subject_resolver.py apps/api/test_professor_subject_scope.py -q
```

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add apps/api/app/services/learning_analytics_service.py apps/api/test_learning_analytics_service.py
git commit -m "feat: aggregate pedagogical analytics from persisted evidence"
```

### Task 6: LLM Pedagogical Summary from Structured JSON

**Files:**
- Create: `apps/api/app/prompts/pedagogical_summary.py`
- Create: `apps/api/app/services/pedagogical_summary_service.py`
- Test: `apps/api/test_pedagogical_summary_service.py`

**Interfaces:**
- Produces:
  - `PEDAGOGICAL_SUMMARY_PROMPT_VERSION = "pedagogical_summary_prompt_v1"`
  - `PEDAGOGICAL_SUMMARY_PROMPT_HASH: str`
  - `build_pedagogical_summary_messages(report_data: dict) -> list[dict[str, str]]`
  - `generate_pedagogical_summary(report_data: dict) -> dict`

- [ ] **Step 1: Write failing summary tests**

Add `apps/api/test_pedagogical_summary_service.py`:

```python
import json

from app.services import pedagogical_summary_service


def _report_data():
    return {
        "student": {"profile_id": "profile-1", "student_id": "lucasllira87", "name": "Lucas"},
        "subject": {"subject_key": "MODELAGEM_DE_DADOS", "display_name": "Modelagem De Dados"},
        "evidence": {"source_interaction_count": 2, "source_interaction_hash": "hash"},
        "dok_distribution": {"1": 1, "2": 0, "3": 1, "4": 0},
        "themes": [{"theme": "Entidades", "count": 1, "average_dok": 1}],
        "activity": [{"date": "2026-07-25", "academic_interactions": 2}],
        "alerts": [],
        "raw_forbidden": {
            "question": "Esta pergunta bruta nao deve entrar no prompt",
            "answer": "Esta resposta bruta nao deve entrar no prompt",
        },
    }


def test_prompt_uses_sanitized_structured_analytics_json_only():
    messages = pedagogical_summary_service.build_pedagogical_summary_messages(_report_data())
    payload = "\n".join(message["content"] for message in messages)

    assert "dok_distribution" in payload
    assert "source_interaction_hash" in payload
    assert "Esta pergunta bruta nao deve entrar no prompt" not in payload
    assert "Esta resposta bruta nao deve entrar no prompt" not in payload


def test_generate_summary_returns_llm_provenance(monkeypatch):
    captured = {}

    async def fake_call(client, messages, temperature, max_tokens):
        captured["messages"] = messages
        return "Resumo pedagogico estruturado."

    monkeypatch.setattr(pedagogical_summary_service, "GROQ_API_KEY", "test-key")
    monkeypatch.setattr(pedagogical_summary_service, "_get_groq_client", lambda: object())
    monkeypatch.setattr(pedagogical_summary_service, "_call_groq", fake_call)

    result = pedagogical_summary_service.generate_pedagogical_summary(_report_data())

    assert result["summary_text"] == "Resumo pedagogico estruturado."
    assert result["summary_model"]
    assert result["summary_prompt_version"] == "pedagogical_summary_prompt_v1"
    assert result["summary_prompt_hash"]
    assert captured["messages"]


def test_generate_summary_without_llm_does_not_fabricate_report(monkeypatch):
    monkeypatch.setattr(pedagogical_summary_service, "GROQ_API_KEY", "")

    result = pedagogical_summary_service.generate_pedagogical_summary(_report_data())

    assert result["summary_text"] is None
    assert result["status"] == "llm_unavailable"
```

- [ ] **Step 2: Run tests and verify failure**

Run: `python -m pytest apps/api/test_pedagogical_summary_service.py -q`

Expected: FAIL because the modules do not exist.

- [ ] **Step 3: Implement prompt and service**

Create `apps/api/app/prompts/pedagogical_summary.py`:

```python
"""Prompt for Pedagogical Analytics V1 report summaries."""
import hashlib
import json


PEDAGOGICAL_SUMMARY_PROMPT_VERSION = "pedagogical_summary_prompt_v1"

PEDAGOGICAL_SUMMARY_SYSTEM_PROMPT = (
    "Voce escreve relatorios pedagogicos para docentes da LumIA. "
    "Use apenas o JSON estruturado recebido. "
    "Nao invente evidencias, nao cite conversas brutas e nao exponha RA como chave tecnica. "
    "Produza: 1) leitura cognitiva, 2) padroes DOK, 3) temas de atencao, "
    "4) recomendacoes pedagogicas acionaveis. "
    "Se houver pouca evidencia, diga explicitamente que a confianca analitica e limitada."
)

PEDAGOGICAL_SUMMARY_PROMPT_HASH = hashlib.sha256(
    PEDAGOGICAL_SUMMARY_SYSTEM_PROMPT.encode("utf-8")
).hexdigest()


def _summary_payload(report_data: dict) -> dict:
    allowed_keys = {
        "analytics_version",
        "student",
        "subject",
        "period_days",
        "evidence",
        "dok_distribution",
        "dok_trend",
        "themes",
        "activity",
        "cognitive_profile",
        "alerts",
    }
    return {key: report_data[key] for key in allowed_keys if key in report_data}


def build_pedagogical_summary_messages(report_data: dict) -> list[dict[str, str]]:
    payload = json.dumps(_summary_payload(report_data), ensure_ascii=False, sort_keys=True)
    return [
        {"role": "system", "content": PEDAGOGICAL_SUMMARY_SYSTEM_PROMPT},
        {"role": "user", "content": f"Analytics estruturado:\n{payload}"},
    ]
```

Create `apps/api/app/services/pedagogical_summary_service.py`:

```python
"""LLM-backed pedagogical summary generation for Analytics V1."""
import asyncio
import logging

from app.config import GROQ_API_KEY, GROQ_MODEL
from app.prompts.pedagogical_summary import (
    PEDAGOGICAL_SUMMARY_PROMPT_HASH,
    PEDAGOGICAL_SUMMARY_PROMPT_VERSION,
    build_pedagogical_summary_messages,
)
from app.services.llm_service import _call_groq, _get_groq_client

logger = logging.getLogger(__name__)


def _run_async(coro):
    try:
        loop = asyncio.get_event_loop()
    except RuntimeError:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
    if loop.is_running():
        return asyncio.run(coro)
    return loop.run_until_complete(coro)


async def _generate_async(report_data: dict) -> dict:
    if not GROQ_API_KEY:
        return {
            "summary_text": None,
            "summary_model": None,
            "summary_prompt_version": PEDAGOGICAL_SUMMARY_PROMPT_VERSION,
            "summary_prompt_hash": PEDAGOGICAL_SUMMARY_PROMPT_HASH,
            "status": "llm_unavailable",
            "error_message": "GROQ_API_KEY not configured",
        }
    try:
        client = _get_groq_client()
        messages = build_pedagogical_summary_messages(report_data)
        text = await _call_groq(client, messages, temperature=0.2, max_tokens=900)
        return {
            "summary_text": text.strip(),
            "summary_model": GROQ_MODEL,
            "summary_prompt_version": PEDAGOGICAL_SUMMARY_PROMPT_VERSION,
            "summary_prompt_hash": PEDAGOGICAL_SUMMARY_PROMPT_HASH,
            "status": "success",
            "error_message": None,
        }
    except Exception as exc:
        logger.warning("Pedagogical summary generation failed: %s", exc)
        return {
            "summary_text": None,
            "summary_model": GROQ_MODEL,
            "summary_prompt_version": PEDAGOGICAL_SUMMARY_PROMPT_VERSION,
            "summary_prompt_hash": PEDAGOGICAL_SUMMARY_PROMPT_HASH,
            "status": "llm_error",
            "error_message": str(exc),
        }


def generate_pedagogical_summary(report_data: dict) -> dict:
    return _run_async(_generate_async(report_data))
```

- [ ] **Step 4: Run summary tests**

Run: `python -m pytest apps/api/test_pedagogical_summary_service.py -q`

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add apps/api/app/prompts/pedagogical_summary.py apps/api/app/services/pedagogical_summary_service.py apps/api/test_pedagogical_summary_service.py
git commit -m "feat: generate pedagogical summaries from structured analytics"
```

### Task 7: Report Cache Integration in LearningAnalyticsService

**Files:**
- Modify: `apps/api/app/services/learning_analytics_service.py`
- Test: `apps/api/test_learning_analytics_service.py`

**Interfaces:**
- Consumes:
  - `pedagogical_summary_service.generate_pedagogical_summary(report_data: dict) -> dict`
  - `learning_store.get_pedagogical_report_cache(...) -> dict | None`
  - `learning_store.save_pedagogical_report_cache(...) -> dict`
- Produces:
  - `LearningAnalyticsService.build_student_report(user_id: str, subject_key: str, profile_id: str, period_days: int = 30, force_rebuild: bool = False) -> dict`

- [ ] **Step 1: Add failing cache integration tests**

Append to `apps/api/test_learning_analytics_service.py`:

```python
def test_build_student_report_uses_cache_when_evidence_hash_matches(monkeypatch, tmp_path):
    learning_store.init_learning_store(tmp_path / "learning.sqlite3")
    student = _seed_student(
        "lucasllira87",
        "Lucas",
        "MODELAGEM_DE_DADOS",
        [{"question": "O que e entidade?", "dok": 1, "confidence": 0.8, "theme": "Entidades"}],
    )
    monkeypatch.setattr(
        "app.services.professor_service.get_professor_subject_refs",
        lambda user_id: [{"raw_subject": "MODELAGEM_DE_DADOS", "subject_key": "MODELAGEM_DE_DADOS", "display_name": "Modelagem De Dados", "sigaa_code": None, "class_section": None}],
    )
    calls = []
    monkeypatch.setattr(
        "app.services.pedagogical_summary_service.generate_pedagogical_summary",
        lambda report_data: calls.append(report_data) or {
            "summary_text": "Resumo gerado",
            "summary_model": "test-model",
            "summary_prompt_version": "pedagogical_summary_prompt_v1",
            "summary_prompt_hash": "prompt-hash",
            "status": "success",
            "error_message": None,
        },
    )

    service = LearningAnalyticsService()
    first = service.build_student_report("dorgival.netto", "MODELAGEM_DE_DADOS", student["profile_id"])
    second = service.build_student_report("dorgival.netto", "MODELAGEM_DE_DADOS", student["profile_id"])

    assert first["cache_status"] == "miss"
    assert second["cache_status"] == "hit"
    assert second["summary"]["summary_text"] == "Resumo gerado"
    assert len(calls) == 1


def test_force_rebuild_bypasses_valid_report_cache(monkeypatch, tmp_path):
    learning_store.init_learning_store(tmp_path / "learning.sqlite3")
    student = _seed_student(
        "lucasllira87",
        "Lucas",
        "MODELAGEM_DE_DADOS",
        [{"question": "O que e entidade?", "dok": 1, "confidence": 0.8, "theme": "Entidades"}],
    )
    monkeypatch.setattr(
        "app.services.professor_service.get_professor_subject_refs",
        lambda user_id: [{"raw_subject": "MODELAGEM_DE_DADOS", "subject_key": "MODELAGEM_DE_DADOS", "display_name": "Modelagem De Dados", "sigaa_code": None, "class_section": None}],
    )
    calls = []
    monkeypatch.setattr(
        "app.services.pedagogical_summary_service.generate_pedagogical_summary",
        lambda report_data: calls.append(report_data) or {
            "summary_text": f"Resumo {len(calls)}",
            "summary_model": "test-model",
            "summary_prompt_version": "pedagogical_summary_prompt_v1",
            "summary_prompt_hash": "prompt-hash",
            "status": "success",
            "error_message": None,
        },
    )

    service = LearningAnalyticsService()
    service.build_student_report("dorgival.netto", "MODELAGEM_DE_DADOS", student["profile_id"])
    rebuilt = service.build_student_report(
        "dorgival.netto",
        "MODELAGEM_DE_DADOS",
        student["profile_id"],
        force_rebuild=True,
    )

    assert rebuilt["cache_status"] == "rebuilt"
    assert rebuilt["summary"]["summary_text"] == "Resumo 2"
    assert len(calls) == 2
```

- [ ] **Step 2: Run integration tests and verify failure**

Run: `python -m pytest apps/api/test_learning_analytics_service.py -q`

Expected: FAIL because `build_student_report` does not exist.

- [ ] **Step 3: Implement cached report building**

Modify `learning_analytics_service.py`:

```python
import json
from app.services import pedagogical_summary_service
```

Add method:

```python
    def build_student_report(
        self,
        user_id: str,
        subject_key: str,
        profile_id: str,
        period_days: int = 30,
        force_rebuild: bool = False,
    ) -> dict:
        report_data = self.build_student_report_data(user_id, subject_key, profile_id, period_days)
        evidence = report_data["evidence"]
        period_start = evidence["period_start"]
        period_end = evidence["period_end"]
        source_hash = evidence["source_interaction_hash"]

        if not force_rebuild:
            cached = learning_store.get_pedagogical_report_cache(
                profile_id=profile_id,
                subject_key=report_data["subject"]["subject_key"],
                period_start=period_start,
                period_end=period_end,
                analytics_version=ANALYTICS_VERSION,
                source_interaction_hash=source_hash,
            )
            if cached is not None:
                cached_report = json.loads(cached["report_json"])
                cached_report["summary"] = {
                    "summary_text": cached["summary_text"],
                    "summary_model": cached["summary_model"],
                    "summary_prompt_version": cached["summary_prompt_version"],
                    "summary_prompt_hash": cached["summary_prompt_hash"],
                    "status": cached["status"],
                    "error_message": cached["error_message"],
                }
                cached_report["cache_status"] = "hit"
                cached_report["generated_at"] = cached["generated_at"]
                return cached_report

        summary = pedagogical_summary_service.generate_pedagogical_summary(report_data)
        cache_status = "rebuilt" if force_rebuild else "miss"
        status = "success" if summary["status"] == "success" else "llm_error"
        learning_store.save_pedagogical_report_cache(
            profile_id=profile_id,
            student_id=report_data["student"]["student_id"],
            subject_key=report_data["subject"]["subject_key"],
            display_name=report_data["subject"]["display_name"],
            period_start=period_start,
            period_end=period_end,
            analytics_version=ANALYTICS_VERSION,
            source_interaction_count=evidence["source_interaction_count"],
            source_interaction_hash=source_hash,
            report=report_data,
            summary_text=summary["summary_text"],
            summary_model=summary["summary_model"],
            summary_prompt_version=summary["summary_prompt_version"],
            summary_prompt_hash=summary["summary_prompt_hash"],
            trace_id=report_data["report_trace_id"],
            status=status,
            error_message=summary["error_message"],
        )
        report_data["summary"] = summary
        report_data["cache_status"] = cache_status
        report_data["generated_at"] = time.time()
        return report_data
```

- [ ] **Step 4: Run analytics and cache tests**

Run:

```bash
python -m pytest apps/api/test_learning_analytics_service.py apps/api/test_pedagogical_report_cache.py apps/api/test_pedagogical_summary_service.py -q
```

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add apps/api/app/services/learning_analytics_service.py apps/api/test_learning_analytics_service.py
git commit -m "feat: cache pedagogical analytics reports by evidence hash"
```

### Task 8: `/analytics` API Routes

**Files:**
- Create: `apps/api/app/routes/analytics.py`
- Modify: `apps/api/app/main.py`
- Test: `apps/api/test_pedagogical_analytics_routes.py`

**Interfaces:**
- Consumes:
  - `LearningAnalyticsService.build_dashboard(...)`
  - `LearningAnalyticsService.get_authorized_subjects(...)`
  - `LearningAnalyticsService.build_subject_analytics(...)`
  - `LearningAnalyticsService.list_subject_students(...)`
  - `LearningAnalyticsService.build_student_report(...)`
  - `require_professor_or_admin`
- Produces endpoints:
  - `GET /analytics/dashboard?period=30`
  - `GET /analytics/subjects`
  - `GET /analytics/subjects/{subject_key}?period=30`
  - `GET /analytics/subjects/{subject_key}/students?period=30`
  - `GET /analytics/subjects/{subject_key}/students/{profile_id}/report?period=30`
  - `POST /analytics/subjects/{subject_key}/students/{profile_id}/report/rebuild?period=30`

- [ ] **Step 1: Write failing route tests**

Add `apps/api/test_pedagogical_analytics_routes.py`:

```python
from fastapi.testclient import TestClient

from app.main import app
from app.services import learning_store


def _seed(tmp_path):
    learning_store.init_learning_store(tmp_path / "learning.sqlite3")
    student = learning_store.upsert_student(
        "lucasllira87",
        "lucasllira87",
        "Lucas",
        "student",
        ["MODELAGEM_DE_DADOS"],
    )
    learning_store.save_student_interaction(
        student_id="lucasllira87",
        profile_id=student["profile_id"],
        chat_id="chat",
        question="O que e entidade?",
        answer="Resposta",
        dok_level=1,
        dok_confidence=0.8,
        theme="Entidades",
        subject="MODELAGEM_DE_DADOS",
        model="test-model",
        lumia_version="test-version",
        trace_id="trace-1",
        timestamp=1000,
        interaction_type="academic",
        learning_eligible=True,
    )
    return student


def test_student_cannot_access_analytics(monkeypatch, tmp_path):
    _seed(tmp_path)
    monkeypatch.setattr(
        "app.services.professor_service.is_professor_of",
        lambda user_id, subject=None: False,
    )

    response = TestClient(app).get("/analytics/dashboard", headers={"X-User-Id": "lucasllira87"})

    assert response.status_code == 403


def test_teacher_dashboard_is_restricted_to_canonical_subject(monkeypatch, tmp_path):
    _seed(tmp_path)
    monkeypatch.setattr(
        "app.services.professor_service.is_professor_of",
        lambda user_id, subject=None: user_id == "dorgival.netto",
    )
    monkeypatch.setattr(
        "app.services.professor_service.get_professor_subject_refs",
        lambda user_id: [{
            "raw_subject": "8103169_-_MODELAGEM_DE_DADOS_-_T02",
            "subject_key": "MODELAGEM_DE_DADOS",
            "display_name": "Modelagem De Dados",
            "sigaa_code": "8103169",
            "class_section": "T02",
        }],
    )

    response = TestClient(app).get("/analytics/dashboard", headers={"X-User-Id": "dorgival.netto"})

    assert response.status_code == 200
    body = response.json()
    assert body["subjects"][0]["subject_key"] == "MODELAGEM_DE_DADOS"
    assert body["totals"]["academic_interactions"] == 1


def test_teacher_report_endpoint_returns_profile_report(monkeypatch, tmp_path):
    student = _seed(tmp_path)
    monkeypatch.setattr(
        "app.services.professor_service.is_professor_of",
        lambda user_id, subject=None: user_id == "dorgival.netto",
    )
    monkeypatch.setattr(
        "app.services.professor_service.get_professor_subject_refs",
        lambda user_id: [{"raw_subject": "MODELAGEM_DE_DADOS", "subject_key": "MODELAGEM_DE_DADOS", "display_name": "Modelagem De Dados", "sigaa_code": None, "class_section": None}],
    )
    monkeypatch.setattr(
        "app.services.pedagogical_summary_service.generate_pedagogical_summary",
        lambda report_data: {
            "summary_text": "Resumo pedagogico",
            "summary_model": "test-model",
            "summary_prompt_version": "pedagogical_summary_prompt_v1",
            "summary_prompt_hash": "prompt-hash",
            "status": "success",
            "error_message": None,
        },
    )

    response = TestClient(app).get(
        f"/analytics/subjects/MODELAGEM_DE_DADOS/students/{student['profile_id']}/report",
        headers={"X-User-Id": "dorgival.netto"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["student"]["profile_id"] == student["profile_id"]
    assert body["summary"]["summary_text"] == "Resumo pedagogico"
```

- [ ] **Step 2: Run route tests and verify failure**

Run: `python -m pytest apps/api/test_pedagogical_analytics_routes.py -q`

Expected: FAIL with 404 for `/analytics/dashboard`.

- [ ] **Step 3: Implement routes**

Create `apps/api/app/routes/analytics.py`:

```python
"""Pedagogical Analytics V1 routes."""
from fastapi import APIRouter, Depends, HTTPException

from app.security import require_professor_or_admin, validate_path_component
from app.services.learning_analytics_service import LearningAnalyticsService


router = APIRouter(prefix="/analytics", tags=["analytics"])


def _period_days(period: str | None) -> int:
    return {"7": 7, "30": 30, "90": 90}.get(period or "30", 30)


def _service() -> LearningAnalyticsService:
    return LearningAnalyticsService()


def _translate_error(exc: Exception) -> HTTPException:
    if isinstance(exc, PermissionError):
        return HTTPException(status_code=403, detail=str(exc))
    if isinstance(exc, LookupError):
        return HTTPException(status_code=404, detail=str(exc))
    return HTTPException(status_code=500, detail="Erro ao gerar analytics pedagogico")


@router.get("/dashboard")
def get_dashboard(
    period: str | None = None,
    user_id: str = Depends(require_professor_or_admin),
):
    try:
        return _service().build_dashboard(user_id, period_days=_period_days(period))
    except Exception as exc:
        raise _translate_error(exc)


@router.get("/subjects")
def get_subjects(user_id: str = Depends(require_professor_or_admin)):
    return {"subjects": _service().get_authorized_subjects(user_id)}


@router.get("/subjects/{subject_key}")
def get_subject_analytics(
    subject_key: str,
    period: str | None = None,
    user_id: str = Depends(require_professor_or_admin),
):
    try:
        return _service().build_subject_analytics(
            user_id,
            validate_path_component(subject_key),
            period_days=_period_days(period),
        )
    except Exception as exc:
        raise _translate_error(exc)


@router.get("/subjects/{subject_key}/students")
def get_subject_students(
    subject_key: str,
    period: str | None = None,
    user_id: str = Depends(require_professor_or_admin),
):
    try:
        return {
            "students": _service().list_subject_students(
                user_id,
                validate_path_component(subject_key),
                period_days=_period_days(period),
            )
        }
    except Exception as exc:
        raise _translate_error(exc)


@router.get("/subjects/{subject_key}/students/{profile_id}/report")
def get_student_report(
    subject_key: str,
    profile_id: str,
    period: str | None = None,
    user_id: str = Depends(require_professor_or_admin),
):
    try:
        return _service().build_student_report(
            user_id,
            validate_path_component(subject_key),
            validate_path_component(profile_id),
            period_days=_period_days(period),
        )
    except Exception as exc:
        raise _translate_error(exc)


@router.post("/subjects/{subject_key}/students/{profile_id}/report/rebuild")
def rebuild_student_report(
    subject_key: str,
    profile_id: str,
    period: str | None = None,
    user_id: str = Depends(require_professor_or_admin),
):
    try:
        return _service().build_student_report(
            user_id,
            validate_path_component(subject_key),
            validate_path_component(profile_id),
            period_days=_period_days(period),
            force_rebuild=True,
        )
    except Exception as exc:
        raise _translate_error(exc)
```

Modify `apps/api/app/main.py`:

```python
from app.routes import chat, health, admin, admin_tokens, sigaa, analytics
```

Add with router registrations:

```python
app.include_router(analytics.router)
```

- [ ] **Step 4: Run route tests and security regression**

Run:

```bash
python -m pytest apps/api/test_pedagogical_analytics_routes.py apps/api/test_security_permissions.py apps/api/test_chat_learning_pipeline.py -q
```

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add apps/api/app/routes/analytics.py apps/api/app/main.py apps/api/test_pedagogical_analytics_routes.py
git commit -m "feat: expose pedagogical analytics api"
```

### Task 9: Frontend API Client and Analytics Components

**Files:**
- Modify: `apps/web/src/lib/api.ts`
- Create: `apps/web/src/components/analytics/AnalyticsDashboardCard.tsx`
- Create: `apps/web/src/components/analytics/DisciplineSelector.tsx`
- Create: `apps/web/src/components/analytics/StudentSelector.tsx`
- Create: `apps/web/src/components/analytics/DOKDistribution.tsx`
- Create: `apps/web/src/components/analytics/ThemeAnalytics.tsx`
- Create: `apps/web/src/components/analytics/ActivityTimeline.tsx`
- Create: `apps/web/src/components/analytics/PedagogicalSummary.tsx`
- Create: `apps/web/src/components/analytics/AlertsPanel.tsx`

**Interfaces:**
- Produces TypeScript exports from `api.ts`:
  - `AnalyticsSubject`
  - `AnalyticsDashboard`
  - `AnalyticsStudent`
  - `PedagogicalReport`
  - `fetchAnalyticsDashboard(period: string): Promise<AnalyticsDashboard>`
  - `fetchAnalyticsStudents(subjectKey: string, period: string): Promise<{ students: AnalyticsStudent[] }>`
  - `fetchPedagogicalReport(subjectKey: string, profileId: string, period: string): Promise<PedagogicalReport>`
  - `rebuildPedagogicalReport(subjectKey: string, profileId: string, period: string): Promise<PedagogicalReport>`

- [ ] **Step 1: Add typed API helpers**

Modify `apps/web/src/lib/api.ts`:

```typescript
async function getJson<T>(url: string, init: RequestInit = {}): Promise<T> {
  const response = await fetch(url, {
    ...init,
    headers: {
      ...getAuthHeaders(init.method !== "GET"),
      ...(init.headers ?? {}),
    },
  });
  if (!response.ok) {
    throw new Error(response.status === 403 ? "Acesso restrito." : `Erro ${response.status}`);
  }
  return response.json() as Promise<T>;
}

export interface AnalyticsSubject {
  raw_subject: string;
  subject_key: string;
  display_name: string;
  sigaa_code?: string | null;
  class_section?: string | null;
  academic_interactions?: number;
  students?: number;
  dok_distribution?: Record<string, number>;
  dominant_themes?: Array<{ theme: string; count: number; average_dok: number; average_confidence: number }>;
  last_interaction_at?: number | null;
}

export interface AnalyticsDashboard {
  analytics_version: string;
  period_days: number;
  totals: { subjects: number; students: number; academic_interactions: number };
  subjects: AnalyticsSubject[];
  generated_at: number;
}

export interface AnalyticsStudent {
  profile_id: string;
  student_id: string;
  name: string;
  academic_interactions: number;
  dok_distribution: Record<string, number>;
  last_interaction_at: number;
}

export interface PedagogicalReport {
  analytics_version: string;
  report_trace_id: string;
  student: { profile_id: string; student_id: string; name: string };
  subject: AnalyticsSubject;
  period_days: number;
  evidence: { source_interaction_count: number; source_interaction_hash: string; period_start: number; period_end: number };
  dok_distribution: Record<string, number>;
  dok_trend: Array<{ interaction_id: string; timestamp: number; dok_level: number; dok_confidence: number; theme?: string | null }>;
  themes: Array<{ theme: string; count: number; average_dok: number; average_confidence: number }>;
  activity: Array<{ date: string; academic_interactions: number }>;
  cognitive_profile: { total_interactions: number; average_dok: number; high_dok_ratio: number; low_dok_ratio: number };
  alerts: Array<{ type: string; severity: string; message: string }>;
  summary?: { summary_text?: string | null; status: string; summary_model?: string | null; summary_prompt_version?: string | null; summary_prompt_hash?: string | null; error_message?: string | null };
  cache_status?: "hit" | "miss" | "rebuilt";
  generated_at?: number;
}

export function fetchAnalyticsDashboard(period: string): Promise<AnalyticsDashboard> {
  return getJson<AnalyticsDashboard>(`/analytics/dashboard?period=${encodeURIComponent(period)}`);
}

export function fetchAnalyticsStudents(subjectKey: string, period: string): Promise<{ students: AnalyticsStudent[] }> {
  return getJson<{ students: AnalyticsStudent[] }>(
    `/analytics/subjects/${encodeURIComponent(subjectKey)}/students?period=${encodeURIComponent(period)}`
  );
}

export function fetchPedagogicalReport(subjectKey: string, profileId: string, period: string): Promise<PedagogicalReport> {
  return getJson<PedagogicalReport>(
    `/analytics/subjects/${encodeURIComponent(subjectKey)}/students/${encodeURIComponent(profileId)}/report?period=${encodeURIComponent(period)}`
  );
}

export function rebuildPedagogicalReport(subjectKey: string, profileId: string, period: string): Promise<PedagogicalReport> {
  return getJson<PedagogicalReport>(
    `/analytics/subjects/${encodeURIComponent(subjectKey)}/students/${encodeURIComponent(profileId)}/report/rebuild?period=${encodeURIComponent(period)}`,
    { method: "POST" }
  );
}
```

- [ ] **Step 2: Create presentation components**

Create components using existing shadcn/ui, Recharts, and lucide-react. Required component props:

```typescript
// AnalyticsDashboardCard.tsx
export function AnalyticsDashboardCard({ title, value, detail, icon: Icon }: {
  title: string;
  value: string | number;
  detail?: string;
  icon: React.ComponentType<{ className?: string }>;
}) { /* render one compact metric card */ }
```

```typescript
// DisciplineSelector.tsx
export function DisciplineSelector({ subjects, value, onChange }: {
  subjects: AnalyticsSubject[];
  value: string;
  onChange: (value: string) => void;
}) { /* render Select with display_name */ }
```

```typescript
// StudentSelector.tsx
export function StudentSelector({ students, value, onChange }: {
  students: AnalyticsStudent[];
  value: string;
  onChange: (value: string) => void;
}) { /* render Select with name and interaction count */ }
```

```typescript
// DOKDistribution.tsx
export function DOKDistribution({ distribution }: {
  distribution: Record<string, number>;
}) { /* render compact bar chart for DOK 1-4 */ }
```

```typescript
// ThemeAnalytics.tsx
export function ThemeAnalytics({ themes }: {
  themes: PedagogicalReport["themes"];
}) { /* render ranked theme table/list */ }
```

```typescript
// ActivityTimeline.tsx
export function ActivityTimeline({ activity }: {
  activity: PedagogicalReport["activity"];
}) { /* render area chart */ }
```

```typescript
// PedagogicalSummary.tsx
export function PedagogicalSummary({ report, onRebuild, isRebuilding }: {
  report: PedagogicalReport | null;
  onRebuild: () => void;
  isRebuilding: boolean;
}) { /* render summary text, cache status, provenance, rebuild button */ }
```

```typescript
// AlertsPanel.tsx
export function AlertsPanel({ alerts }: {
  alerts: PedagogicalReport["alerts"];
}) { /* render alert list or empty state */ }
```

- [ ] **Step 3: Build frontend**

Run: `npm --prefix apps/web run build`

Expected: PASS. If TypeScript errors appear because component imports use `React.ComponentType`, add `import type React from "react";` to the affected component.

- [ ] **Step 4: Commit**

```bash
git add apps/web/src/lib/api.ts apps/web/src/components/analytics
git commit -m "feat: add pedagogical analytics frontend client"
```

### Task 10: Replace `/analytics` Page UX

**Files:**
- Replace: `apps/web/src/pages/Analytics.tsx`
- Optionally modify: `apps/web/src/App.tsx` only if route visibility needs correction for teacher/admin roles.

**Interfaces:**
- Consumes all frontend helpers/components from Task 9.
- Behavior:
  - Fetch dashboard from `/analytics/dashboard`.
  - Select first available discipline.
  - Fetch students for selected discipline.
  - Select first available student.
  - Fetch report for selected student.
  - Rebuild report on explicit teacher action.

- [ ] **Step 1: Replace page with decision-support workflow**

Replace `apps/web/src/pages/Analytics.tsx` with a page that:

```typescript
import { useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import { ArrowLeft, BookOpen, Brain, MessageSquare, Users } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import {
  AnalyticsDashboard,
  AnalyticsStudent,
  PedagogicalReport,
  fetchAnalyticsDashboard,
  fetchAnalyticsStudents,
  fetchPedagogicalReport,
  rebuildPedagogicalReport,
} from "@/lib/api";
import { AnalyticsDashboardCard } from "@/components/analytics/AnalyticsDashboardCard";
import { DisciplineSelector } from "@/components/analytics/DisciplineSelector";
import { StudentSelector } from "@/components/analytics/StudentSelector";
import { DOKDistribution } from "@/components/analytics/DOKDistribution";
import { ThemeAnalytics } from "@/components/analytics/ThemeAnalytics";
import { ActivityTimeline } from "@/components/analytics/ActivityTimeline";
import { PedagogicalSummary } from "@/components/analytics/PedagogicalSummary";
import { AlertsPanel } from "@/components/analytics/AlertsPanel";

const PERIOD_OPTIONS = [
  { value: "7", label: "7 dias" },
  { value: "30", label: "30 dias" },
  { value: "90", label: "90 dias" },
];

export default function Analytics() {
  const navigate = useNavigate();
  const [period, setPeriod] = useState("30");
  const [dashboard, setDashboard] = useState<AnalyticsDashboard | null>(null);
  const [selectedSubject, setSelectedSubject] = useState("");
  const [students, setStudents] = useState<AnalyticsStudent[]>([]);
  const [selectedProfile, setSelectedProfile] = useState("");
  const [report, setReport] = useState<PedagogicalReport | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [isRebuilding, setIsRebuilding] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    setIsLoading(true);
    setError(null);
    fetchAnalyticsDashboard(period)
      .then((result) => {
        if (!active) return;
        setDashboard(result);
        setSelectedSubject((current) =>
          result.subjects.some((subject) => subject.subject_key === current)
            ? current
            : result.subjects[0]?.subject_key ?? ""
        );
      })
      .catch((err) => {
        if (!active) return;
        setDashboard(null);
        setStudents([]);
        setReport(null);
        setError(err instanceof Error ? err.message : "Erro ao carregar analytics");
      })
      .finally(() => {
        if (active) setIsLoading(false);
      });
    return () => {
      active = false;
    };
  }, [period]);

  useEffect(() => {
    if (!selectedSubject) {
      setStudents([]);
      setSelectedProfile("");
      return;
    }
    fetchAnalyticsStudents(selectedSubject, period)
      .then((result) => {
        setStudents(result.students);
        setSelectedProfile((current) =>
          result.students.some((student) => student.profile_id === current)
            ? current
            : result.students[0]?.profile_id ?? ""
        );
      })
      .catch((err) => setError(err instanceof Error ? err.message : "Erro ao carregar estudantes"));
  }, [period, selectedSubject]);

  useEffect(() => {
    if (!selectedSubject || !selectedProfile) {
      setReport(null);
      return;
    }
    fetchPedagogicalReport(selectedSubject, selectedProfile, period)
      .then(setReport)
      .catch((err) => setError(err instanceof Error ? err.message : "Erro ao carregar relatorio"));
  }, [period, selectedSubject, selectedProfile]);

  const subject = useMemo(
    () => dashboard?.subjects.find((item) => item.subject_key === selectedSubject),
    [dashboard, selectedSubject]
  );

  const handleRebuild = async () => {
    if (!selectedSubject || !selectedProfile) return;
    setIsRebuilding(true);
    try {
      setReport(await rebuildPedagogicalReport(selectedSubject, selectedProfile, period));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Erro ao reconstruir relatorio");
    } finally {
      setIsRebuilding(false);
    }
  };

  return (
    <div className="min-h-screen bg-background">
      <main className="mx-auto flex w-full max-w-7xl flex-col gap-5 px-4 py-4 sm:px-6 lg:px-8">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <Button variant="ghost" size="sm" onClick={() => navigate("/dashboard")}>
            <ArrowLeft className="mr-2 h-4 w-4" />
            Voltar
          </Button>
          <div className="flex items-center gap-2">
            {PERIOD_OPTIONS.map((option) => (
              <Button
                key={option.value}
                variant={period === option.value ? "default" : "outline"}
                size="sm"
                onClick={() => setPeriod(option.value)}
              >
                {option.label}
              </Button>
            ))}
          </div>
        </div>

        <header className="flex flex-col gap-1">
          <h1 className="text-2xl font-semibold tracking-normal">Analytics pedagogico</h1>
          <p className="text-sm text-muted-foreground">
            Evidencias cognitivas por disciplina, estudante e historico DOK persistido.
          </p>
        </header>

        {isLoading ? (
          <Card><CardContent className="py-10 text-center text-muted-foreground">Carregando analytics...</CardContent></Card>
        ) : error ? (
          <Card className="border-destructive"><CardContent className="py-8 text-center text-destructive">{error}</CardContent></Card>
        ) : !dashboard || dashboard.subjects.length === 0 ? (
          <Card><CardContent className="py-10 text-center text-muted-foreground">Nenhuma evidencia academica encontrada para suas disciplinas.</CardContent></Card>
        ) : (
          <>
            <section className="grid gap-3 md:grid-cols-4">
              <AnalyticsDashboardCard title="Disciplinas" value={dashboard.totals.subjects} icon={BookOpen} />
              <AnalyticsDashboardCard title="Estudantes" value={dashboard.totals.students} icon={Users} />
              <AnalyticsDashboardCard title="Interacoes academicas" value={dashboard.totals.academic_interactions} icon={MessageSquare} />
              <AnalyticsDashboardCard title="Versao" value={dashboard.analytics_version.replace("pedagogical_", "")} icon={Brain} />
            </section>

            <section className="grid gap-4 lg:grid-cols-[minmax(260px,340px)_1fr]">
              <div className="space-y-4">
                <DisciplineSelector subjects={dashboard.subjects} value={selectedSubject} onChange={setSelectedSubject} />
                <StudentSelector students={students} value={selectedProfile} onChange={setSelectedProfile} />
                {subject?.dok_distribution && <DOKDistribution distribution={subject.dok_distribution} />}
              </div>

              <div className="space-y-4">
                <PedagogicalSummary report={report} onRebuild={handleRebuild} isRebuilding={isRebuilding} />
                {report && (
                  <div className="grid gap-4 xl:grid-cols-2">
                    <DOKDistribution distribution={report.dok_distribution} />
                    <AlertsPanel alerts={report.alerts} />
                    <ThemeAnalytics themes={report.themes} />
                    <ActivityTimeline activity={report.activity} />
                  </div>
                )}
              </div>
            </section>
          </>
        )}
      </main>
    </div>
  );
}
```

- [ ] **Step 2: Ensure the UI uses no `/admin/analytics` fetch**

Run: `rg -n "/admin/analytics|get_analytics_by_subject" apps/web/src`

Expected: no `/admin/analytics` match inside `apps/web/src/pages/Analytics.tsx`.

- [ ] **Step 3: Build frontend**

Run: `npm --prefix apps/web run build`

Expected: PASS.

- [ ] **Step 4: Commit**

```bash
git add apps/web/src/pages/Analytics.tsx apps/web/src/App.tsx
git commit -m "feat: replace analytics page with pedagogical dashboard"
```

### Task 11: Documentation, Full Verification, and Review

**Files:**
- Create: `docs/architecture/pedagogical_analytics_v1.md`
- Modify: `docs/superpowers/specs/2026-07-25-pedagogical-analytics-v1-design.md`

**Interfaces:**
- Consumes all implemented behavior.
- Produces final architecture documentation and validation evidence.

- [ ] **Step 1: Write architecture documentation**

Create `docs/architecture/pedagogical_analytics_v1.md` with these sections:

```markdown
# Pedagogical Analytics V1

## Purpose

Pedagogical Analytics V1 gives teachers and admins a decision-support view over persisted academic learning evidence. It does not read live chat state and it does not expose analytics to students.

## Identity Model

`profile_id` is LumIA's permanent internal student identity. Institutional identifiers such as RA and SIGAA user IDs are attributes, not relational keys for analytics.

## Subject Resolution

Teacher SIGAA labels and student subject labels are resolved into `subject_key` through `subject_resolver.canonical_subject_key`. Example: `8103169_-_MODELAGEM_DE_DADOS_-_T02` and `MODELAGEM_DE_DADOS` both resolve to `MODELAGEM_DE_DADOS`.

No production code hardcodes a teacher, student, or discipline. The Dorgival/Modelagem case exists only as a regression case.

## Evidence Sources

Analytics uses only rows where `student_interactions.interaction_type = 'academic'` and `student_interactions.learning_eligible = 1`.

## Report Cache

`pedagogical_report_cache` stores derived reports keyed by `profile_id`, `subject_key`, period, analytics version, and source interaction hash. The cache is not a source of truth; it is rebuilt from persisted interactions.

## LLM Summary

The LLM receives sanitized structured analytics JSON only. Raw chat history is not sent to the summary prompt.

## API

- `GET /analytics/dashboard`
- `GET /analytics/subjects`
- `GET /analytics/subjects/{subject_key}`
- `GET /analytics/subjects/{subject_key}/students`
- `GET /analytics/subjects/{subject_key}/students/{profile_id}/report`
- `POST /analytics/subjects/{subject_key}/students/{profile_id}/report/rebuild`

## Future Readiness

The service boundary keeps evidence, derived profiles, reports, and observability separate so Out-of-Order DOK, Semantic Recurrence, and the Pedagogical Intervention Engine can consume the same persisted evidence.
```

- [ ] **Step 2: Update design spec implementation notes**

Append to `docs/superpowers/specs/2026-07-25-pedagogical-analytics-v1-design.md`:

```markdown
## Implementation Notes

The implementation plan is `docs/superpowers/plans/2026-07-26-pedagogical-analytics-v1.md`.

The production subject resolver is generic. `dorgival.netto` and `MODELAGEM_DE_DADOS` are acceptance fixtures for the SIGAA naming mismatch, not special-case production logic.
```

- [ ] **Step 3: Run backend unit and integration tests**

Run:

```bash
python -m pytest apps/api/test_subject_resolver.py apps/api/test_professor_subject_scope.py apps/api/test_pedagogical_report_cache.py apps/api/test_learning_analytics_evidence.py apps/api/test_learning_analytics_service.py apps/api/test_pedagogical_summary_service.py apps/api/test_pedagogical_analytics_routes.py apps/api/test_learning_store.py apps/api/test_chat_learning_pipeline.py apps/api/test_security_permissions.py -q
```

Expected: PASS.

- [ ] **Step 4: Run frontend build**

Run: `npm --prefix apps/web run build`

Expected: PASS.

- [ ] **Step 5: Run route and string regressions**

Run:

```bash
rg -n "dorgival|lucasllira87|MODELAGEM_DE_DADOS" apps/api/app apps/web/src
```

Expected: no production-code hardcoding. Matches are allowed only in tests and docs.

Run:

```bash
rg -n "/admin/analytics" apps/web/src/pages/Analytics.tsx apps/web/src/components/analytics apps/web/src/lib/api.ts
```

Expected: no output.

- [ ] **Step 6: Inspect git state before final commit**

Run: `git status --short`

Expected: only files touched by this plan are modified/untracked.

- [ ] **Step 7: Commit docs and final verification notes**

```bash
git add docs/architecture/pedagogical_analytics_v1.md docs/superpowers/specs/2026-07-25-pedagogical-analytics-v1-design.md
git commit -m "docs: document pedagogical analytics v1 architecture"
```

- [ ] **Step 8: Final review**

Run:

```bash
git log --oneline -12
git status --short
```

Expected: branch contains focused commits for resolver, scope, cache, evidence queries, analytics service, summary service, routes, frontend client, frontend page, and docs. Dirty state must contain no implementation files from this plan.
