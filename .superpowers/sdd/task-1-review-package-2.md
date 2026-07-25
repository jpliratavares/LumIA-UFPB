# Review Package Task 1 Re-review

## Base
e956da464304a208eee45a32e7d3ddacc0ed5f4b

## Head
27d4bac76edf1bb270e1969d1bdee127d0a8ed3f

## Commits
27d4bac fix: validate dok level types
8805fe3 feat: add sqlite learning store

## Stat
 apps/api/app/config.py                  |   4 +
 apps/api/app/services/learning_store.py | 261 ++++++++++++++++++++++++++++++++
 apps/api/test_learning_store.py         | 183 ++++++++++++++++++++++
 3 files changed, 448 insertions(+)

## Diff
diff --git a/apps/api/app/config.py b/apps/api/app/config.py
index ee97f02..bd295ff 100644
--- a/apps/api/app/config.py
+++ b/apps/api/app/config.py
@@ -16,20 +16,24 @@ if PROJECT_ROOT.name == "api" and PROJECT_ROOT.parent.name == "apps":
 
 def _resolve_project_path(raw: str) -> Path:
     path = Path(raw)
     return path if path.is_absolute() else (PROJECT_ROOT / path)
 
 
 # Diretórios
 DATA_DIR = _resolve_project_path(os.getenv("DATA_DIR", "data"))
 INDEX_DIR = DATA_DIR / "_indices"
 ARTICLES_DIR = _resolve_project_path(os.getenv("ARTICLES_DIR", "docs/articles"))
+LEARNING_DB_PATH = _resolve_project_path(
+    os.getenv("LEARNING_DB_PATH", str(DATA_DIR / "learning.sqlite3"))
+)
+LUMIA_VERSION = os.getenv("LUMIA_VERSION", "0.3.0")
 
 # RAG
 EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "sentence-transformers/all-MiniLM-L6-v2")
 EMBEDDING_WORKERS = int(os.getenv("EMBEDDING_WORKERS", "0"))  # 0=auto (CPU count), 1=sequencial
 EMBEDDING_BATCH_SIZE = int(os.getenv("EMBEDDING_BATCH_SIZE", "128"))
 TOP_K = int(os.getenv("TOP_K", "5"))
 TOP_K_FINAL = int(os.getenv("TOP_K_FINAL", "3"))
 CHUNK_SIZE = int(os.getenv("CHUNK_SIZE", "1000"))
 CHUNK_OVERLAP = int(os.getenv("CHUNK_OVERLAP", "200"))
 MIN_SCORE_THRESHOLD = float(os.getenv("MIN_SCORE_THRESHOLD", "0.3"))
diff --git a/apps/api/app/services/learning_store.py b/apps/api/app/services/learning_store.py
new file mode 100644
index 0000000..f4e0208
--- /dev/null
+++ b/apps/api/app/services/learning_store.py
@@ -0,0 +1,261 @@
+import json
+import sqlite3
+import time
+import uuid
+from pathlib import Path
+
+from app.config import LEARNING_DB_PATH
+
+
+_db_path = Path(LEARNING_DB_PATH)
+
+
+def _connect() -> sqlite3.Connection:
+    _db_path.parent.mkdir(parents=True, exist_ok=True)
+    connection = sqlite3.connect(_db_path)
+    connection.row_factory = sqlite3.Row
+    return connection
+
+
+def _row_to_dict(row: sqlite3.Row | None) -> dict | None:
+    return dict(row) if row is not None else None
+
+
+def _json(value: dict | list) -> str:
+    return json.dumps(value, ensure_ascii=False)
+
+
+def init_learning_store(db_path: Path | str | None = None) -> None:
+    global _db_path
+    if db_path is not None:
+        _db_path = Path(db_path)
+    with _connect() as connection:
+        connection.executescript(
+            """
+            CREATE TABLE IF NOT EXISTS students (
+                id INTEGER PRIMARY KEY AUTOINCREMENT,
+                student_id TEXT NOT NULL UNIQUE,
+                sigaa_user_id TEXT NOT NULL,
+                profile_id TEXT NOT NULL UNIQUE,
+                name TEXT NOT NULL,
+                role TEXT NOT NULL,
+                subjects_json TEXT NOT NULL,
+                created_at REAL NOT NULL,
+                updated_at REAL NOT NULL
+            );
+            CREATE TABLE IF NOT EXISTS student_interactions (
+                id INTEGER PRIMARY KEY AUTOINCREMENT,
+                interaction_id TEXT NOT NULL UNIQUE,
+                student_id TEXT NOT NULL,
+                profile_id TEXT NOT NULL,
+                chat_id TEXT NOT NULL,
+                question TEXT NOT NULL,
+                answer TEXT NOT NULL,
+                dok_level INTEGER NOT NULL,
+                dok_confidence REAL NOT NULL,
+                theme TEXT,
+                subject TEXT,
+                timestamp REAL NOT NULL,
+                model TEXT,
+                lumia_version TEXT,
+                trace_id TEXT
+            );
+            CREATE TABLE IF NOT EXISTS student_learning_profiles (
+                id INTEGER PRIMARY KEY AUTOINCREMENT,
+                student_id TEXT NOT NULL UNIQUE,
+                profile_id TEXT NOT NULL,
+                cognitive_profile_json TEXT NOT NULL,
+                dok_distribution_json TEXT NOT NULL,
+                analysis_version TEXT NOT NULL,
+                model TEXT,
+                lumia_version TEXT,
+                created_at REAL NOT NULL,
+                updated_at REAL NOT NULL
+            );
+            CREATE TABLE IF NOT EXISTS pipeline_metrics (
+                id INTEGER PRIMARY KEY AUTOINCREMENT,
+                trace_id TEXT NOT NULL UNIQUE,
+                student_id TEXT NOT NULL,
+                chat_id TEXT,
+                subject TEXT,
+                pipeline_times_json TEXT NOT NULL,
+                tokens_json TEXT NOT NULL,
+                processing_times_json TEXT NOT NULL,
+                status TEXT NOT NULL,
+                model TEXT,
+                lumia_version TEXT,
+                created_at REAL NOT NULL
+            );
+            """
+        )
+
+
+def upsert_student(
+    student_id: str,
+    sigaa_user_id: str,
+    name: str,
+    role: str,
+    subjects: list[str],
+) -> dict:
+    now = time.time()
+    with _connect() as connection:
+        existing = connection.execute(
+            "SELECT profile_id FROM students WHERE student_id = ?", (student_id,)
+        ).fetchone()
+        profile_id = existing["profile_id"] if existing else str(uuid.uuid4())
+        connection.execute(
+            """
+            INSERT INTO students
+                (student_id, sigaa_user_id, profile_id, name, role, subjects_json,
+                 created_at, updated_at)
+            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
+            ON CONFLICT(student_id) DO UPDATE SET
+                sigaa_user_id = excluded.sigaa_user_id,
+                name = excluded.name,
+                role = excluded.role,
+                subjects_json = excluded.subjects_json,
+                updated_at = excluded.updated_at
+            """,
+            (student_id, sigaa_user_id, profile_id, name, role, _json(subjects), now, now),
+        )
+        return _row_to_dict(
+            connection.execute("SELECT * FROM students WHERE student_id = ?", (student_id,)).fetchone()
+        )
+
+
+def get_student(student_id: str) -> dict | None:
+    with _connect() as connection:
+        return _row_to_dict(
+            connection.execute("SELECT * FROM students WHERE student_id = ?", (student_id,)).fetchone()
+        )
+
+
+def save_student_interaction(
+    student_id: str,
+    profile_id: str,
+    chat_id: str,
+    question: str,
+    answer: str,
+    dok_level: int,
+    dok_confidence: float,
+    theme: str | None,
+    subject: str | None,
+    model: str | None,
+    lumia_version: str | None,
+    trace_id: str | None,
+    timestamp: float | None = None,
+) -> dict:
+    if type(dok_level) is not int or dok_level not in {1, 2, 3, 4}:
+        raise ValueError("dok_level must be between 1 and 4")
+    confidence = max(0.0, min(1.0, float(dok_confidence)))
+    interaction_id = str(uuid.uuid4())
+    with _connect() as connection:
+        connection.execute(
+            """
+            INSERT INTO student_interactions
+                (interaction_id, student_id, profile_id, chat_id, question, answer,
+                 dok_level, dok_confidence, theme, subject, timestamp, model,
+                 lumia_version, trace_id)
+            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
+            """,
+            (interaction_id, student_id, profile_id, chat_id, question, answer, dok_level,
+             confidence, theme, subject, timestamp if timestamp is not None else time.time(),
+             model, lumia_version, trace_id),
+        )
+        return _row_to_dict(
+            connection.execute(
+                "SELECT * FROM student_interactions WHERE interaction_id = ?", (interaction_id,)
+            ).fetchone()
+        )
+
+
+def list_student_interactions(student_id: str, limit: int = 100) -> list[dict]:
+    with _connect() as connection:
+        rows = connection.execute(
+            "SELECT * FROM student_interactions WHERE student_id = ? ORDER BY timestamp ASC LIMIT ?",
+            (student_id, max(0, limit)),
+        ).fetchall()
+        return [dict(row) for row in rows]
+
+
+def save_student_learning_profile(
+    student_id: str,
+    profile_id: str,
+    cognitive_profile: dict,
+    dok_distribution: dict,
+    analysis_version: str,
+    model: str | None,
+    lumia_version: str | None,
+) -> dict:
+    now = time.time()
+    with _connect() as connection:
+        connection.execute(
+            """
+            INSERT INTO student_learning_profiles
+                (student_id, profile_id, cognitive_profile_json, dok_distribution_json,
+                 analysis_version, model, lumia_version, created_at, updated_at)
+            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
+            ON CONFLICT(student_id) DO UPDATE SET
+                profile_id = excluded.profile_id,
+                cognitive_profile_json = excluded.cognitive_profile_json,
+                dok_distribution_json = excluded.dok_distribution_json,
+                analysis_version = excluded.analysis_version,
+                model = excluded.model,
+                lumia_version = excluded.lumia_version,
+                updated_at = excluded.updated_at
+            """,
+            (student_id, profile_id, _json(cognitive_profile), _json(dok_distribution),
+             analysis_version, model, lumia_version, now, now),
+        )
+        return _row_to_dict(
+            connection.execute(
+                "SELECT * FROM student_learning_profiles WHERE student_id = ?", (student_id,)
+            ).fetchone()
+        )
+
+
+def get_student_learning_profile(student_id: str) -> dict | None:
+    with _connect() as connection:
+        return _row_to_dict(
+            connection.execute(
+                "SELECT * FROM student_learning_profiles WHERE student_id = ?", (student_id,)
+            ).fetchone()
+        )
+
+
+def save_pipeline_metrics(
+    trace_id: str,
+    student_id: str,
+    chat_id: str | None,
+    subject: str | None,
+    pipeline_times: dict,
+    tokens: dict,
+    processing_times: dict,
+    status: str,
+    model: str | None,
+    lumia_version: str | None,
+) -> dict:
+    with _connect() as connection:
+        connection.execute(
+            """
+            INSERT INTO pipeline_metrics
+                (trace_id, student_id, chat_id, subject, pipeline_times_json, tokens_json,
+                 processing_times_json, status, model, lumia_version, created_at)
+            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
+            ON CONFLICT(trace_id) DO UPDATE SET
+                student_id = excluded.student_id,
+                chat_id = excluded.chat_id,
+                subject = excluded.subject,
+                pipeline_times_json = excluded.pipeline_times_json,
+                tokens_json = excluded.tokens_json,
+                processing_times_json = excluded.processing_times_json,
+                status = excluded.status,
+                model = excluded.model,
+                lumia_version = excluded.lumia_version
+            """,
+            (trace_id, student_id, chat_id, subject, _json(pipeline_times), _json(tokens),
+             _json(processing_times), status, model, lumia_version, time.time()),
+        )
+        return _row_to_dict(
+            connection.execute("SELECT * FROM pipeline_metrics WHERE trace_id = ?", (trace_id,)).fetchone()
+        )
diff --git a/apps/api/test_learning_store.py b/apps/api/test_learning_store.py
new file mode 100644
index 0000000..f15a537
--- /dev/null
+++ b/apps/api/test_learning_store.py
@@ -0,0 +1,183 @@
+import json
+import sqlite3
+
+import pytest
+
+from app.services import learning_store
+
+
+def test_init_learning_store_creates_required_tables(tmp_path):
+    db_path = tmp_path / "learning.sqlite3"
+
+    learning_store.init_learning_store(db_path)
+
+    with sqlite3.connect(db_path) as conn:
+        tables = {
+            row[0]
+            for row in conn.execute(
+                "select name from sqlite_master where type = 'table'"
+            ).fetchall()
+        }
+
+    assert {
+        "students",
+        "student_interactions",
+        "student_learning_profiles",
+        "pipeline_metrics",
+    }.issubset(tables)
+
+
+def test_upsert_student_generates_and_reuses_profile_id(tmp_path):
+    db_path = tmp_path / "learning.sqlite3"
+    learning_store.init_learning_store(db_path)
+
+    first = learning_store.upsert_student(
+        student_id="alice",
+        sigaa_user_id="alice.sigaa",
+        name="Alice",
+        role="student",
+        subjects=["CALCULO_I"],
+    )
+    second = learning_store.upsert_student(
+        student_id="alice",
+        sigaa_user_id="alice.sigaa",
+        name="Alice Silva",
+        role="student",
+        subjects=["CALCULO_I", "FISICA_I"],
+    )
+
+    assert first["profile_id"] == second["profile_id"]
+    assert second["name"] == "Alice Silva"
+    assert json.loads(second["subjects_json"]) == ["CALCULO_I", "FISICA_I"]
+
+
+def test_student_interaction_round_trips_and_orders_by_timestamp(tmp_path):
+    learning_store.init_learning_store(tmp_path / "learning.sqlite3")
+    student = learning_store.upsert_student(
+        "alice", "alice.sigaa", "Alice", "student", ["CALCULO_I"]
+    )
+
+    first = learning_store.save_student_interaction(
+        student_id="alice",
+        profile_id=student["profile_id"],
+        chat_id="chat-1",
+        question="O que e derivada?",
+        answer="Derivada mede taxa de variacao.",
+        dok_level=1,
+        dok_confidence=0.82,
+        theme="Definicao de derivada",
+        subject="CALCULO_I",
+        model="test-model",
+        lumia_version="test-version",
+        trace_id="trace-1",
+        timestamp=10,
+    )
+    learning_store.save_student_interaction(
+        student_id="alice",
+        profile_id=student["profile_id"],
+        chat_id="chat-1",
+        question="Justifique a regra.",
+        answer="Porque...",
+        dok_level=3,
+        dok_confidence=1.4,
+        theme="Regra",
+        subject="CALCULO_I",
+        model="test-model",
+        lumia_version="test-version",
+        trace_id="trace-2",
+        timestamp=20,
+    )
+
+    interactions = learning_store.list_student_interactions("alice")
+
+    assert interactions[0]["interaction_id"] == first["interaction_id"]
+    assert interactions[0]["question"] == "O que e derivada?"
+    assert interactions[0]["dok_confidence"] == 0.82
+    assert interactions[1]["dok_confidence"] == 1.0
+
+
+def test_student_interaction_rejects_invalid_dok_level(tmp_path):
+    learning_store.init_learning_store(tmp_path / "learning.sqlite3")
+
+    try:
+        learning_store.save_student_interaction(
+            student_id="alice",
+            profile_id="profile",
+            chat_id="chat-1",
+            question="Question",
+            answer="Answer",
+            dok_level=5,
+            dok_confidence=0.5,
+            theme=None,
+            subject=None,
+            model=None,
+            lumia_version=None,
+            trace_id=None,
+        )
+    except ValueError as error:
+        assert "dok_level" in str(error)
+    else:
+        raise AssertionError("invalid DOK level should be rejected")
+
+
+@pytest.mark.parametrize("dok_level", [1.0, True])
+def test_student_interaction_rejects_non_integer_dok_level(tmp_path, dok_level):
+    learning_store.init_learning_store(tmp_path / "learning.sqlite3")
+
+    with pytest.raises(ValueError, match="dok_level"):
+        learning_store.save_student_interaction(
+            student_id="alice",
+            profile_id="profile",
+            chat_id="chat-1",
+            question="Question",
+            answer="Answer",
+            dok_level=dok_level,
+            dok_confidence=0.5,
+            theme=None,
+            subject=None,
+            model=None,
+            lumia_version=None,
+            trace_id=None,
+        )
+
+
+def test_learning_profile_and_pipeline_metrics_round_trip_json(tmp_path):
+    db_path = tmp_path / "learning.sqlite3"
+    learning_store.init_learning_store(db_path)
+    student = learning_store.upsert_student(
+        "alice", "alice.sigaa", "Alice", "student", ["CALCULO_I"]
+    )
+
+    profile = learning_store.save_student_learning_profile(
+        student_id="alice",
+        profile_id=student["profile_id"],
+        cognitive_profile={"observations": ["progress"]},
+        dok_distribution={"counts": {"1": 2, "2": 1}},
+        analysis_version="cognitive_progression_v1",
+        model="test-model",
+        lumia_version="test-version",
+    )
+    metrics = learning_store.save_pipeline_metrics(
+        trace_id="trace-1",
+        student_id="alice",
+        chat_id="chat-1",
+        subject="CALCULO_I",
+        pipeline_times={"total": 1.2},
+        tokens={"prompt": 10},
+        processing_times={"retrieval": 0.2},
+        status="success",
+        model="test-model",
+        lumia_version="test-version",
+    )
+
+    assert json.loads(learning_store.get_student_learning_profile("alice")["cognitive_profile_json"]) == {
+        "observations": ["progress"]
+    }
+    assert json.loads(profile["dok_distribution_json"]) == {"counts": {"1": 2, "2": 1}}
+    with sqlite3.connect(db_path) as connection:
+        row = connection.execute(
+            "select pipeline_times_json, tokens_json, processing_times_json from pipeline_metrics"
+        ).fetchone()
+    assert json.loads(row[0]) == {"total": 1.2}
+    assert json.loads(row[1]) == {"prompt": 10}
+    assert json.loads(metrics["processing_times_json"]) == {"retrieval": 0.2}
