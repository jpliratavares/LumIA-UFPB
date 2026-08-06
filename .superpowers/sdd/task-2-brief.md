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

