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

