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

