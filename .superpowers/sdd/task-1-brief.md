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


