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

