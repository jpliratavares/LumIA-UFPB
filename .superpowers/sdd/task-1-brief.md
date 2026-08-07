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

