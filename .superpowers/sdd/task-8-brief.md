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

