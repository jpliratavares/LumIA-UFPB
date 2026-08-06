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

