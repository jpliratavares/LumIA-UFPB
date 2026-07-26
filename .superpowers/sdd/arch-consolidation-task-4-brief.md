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

