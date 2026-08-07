### Task 5: LearningAnalyticsService Aggregations

**Files:**
- Create: `apps/api/app/services/learning_analytics_service.py`
- Test: `apps/api/test_learning_analytics_service.py`

**Interfaces:**
- Consumes:
  - `professor_service.get_professor_subject_refs(user_id: str) -> list[dict]`
  - `subject_resolver.resolve_subject(raw_subject: str) -> SubjectResolution`
  - `learning_store.list_students_with_academic_evidence() -> list[dict]`
  - `learning_store.list_academic_interactions_for_profiles(profile_ids: list[str], limit: int | None = None) -> list[dict]`
  - `learning_store.list_academic_interactions_by_profile_id(profile_id: str, limit: int | None = None) -> list[dict]`
  - `learning_store.build_interaction_evidence_hash(interactions: list[dict]) -> str`
- Produces:
  - `ANALYTICS_VERSION = "pedagogical_analytics_v1"`
  - `LearningAnalyticsService`
  - `LearningAnalyticsService.get_authorized_subjects(user_id: str) -> list[dict]`
  - `LearningAnalyticsService.build_dashboard(user_id: str, period_days: int = 30) -> dict`
  - `LearningAnalyticsService.build_subject_analytics(user_id: str, subject_key: str, period_days: int = 30) -> dict`
  - `LearningAnalyticsService.list_subject_students(user_id: str, subject_key: str, period_days: int = 30) -> list[dict]`
  - `LearningAnalyticsService.build_student_report_data(user_id: str, subject_key: str, profile_id: str, period_days: int = 30) -> dict`

- [ ] **Step 1: Write failing aggregation tests**

Add `apps/api/test_learning_analytics_service.py`:

```python
import json

from app.services import learning_store
from app.services.learning_analytics_service import LearningAnalyticsService


def _seed_student(student_id, name, subject, dok_rows):
    student = learning_store.upsert_student(student_id, student_id, name, "student", [subject])
    for index, row in enumerate(dok_rows):
        learning_store.save_student_interaction(
            student_id=student_id,
            profile_id=student["profile_id"],
            chat_id="chat",
            question=row["question"],
            answer="Resposta",
            dok_level=row["dok"],
            dok_confidence=row["confidence"],
            theme=row["theme"],
            subject=subject,
            model="test-model",
            lumia_version="test-version",
            trace_id=f"{student_id}-{index}",
            timestamp=1000.0 + index,
            interaction_type="academic",
            learning_eligible=True,
        )
    return student


def test_dashboard_uses_teacher_canonical_subject_scope(monkeypatch, tmp_path):
    learning_store.init_learning_store(tmp_path / "learning.sqlite3")
    _seed_student(
        "lucasllira87",
        "Lucas",
        "MODELAGEM_DE_DADOS",
        [{"question": "O que e entidade?", "dok": 1, "confidence": 0.8, "theme": "Entidades"}],
    )
    _seed_student(
        "ana",
        "Ana",
        "BANCO_DE_DADOS",
        [{"question": "O que e SQL?", "dok": 1, "confidence": 0.8, "theme": "SQL"}],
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
    monkeypatch.setattr("app.services.professor_service.PROFESSOR_DEV_IDS", set())

    dashboard = LearningAnalyticsService().build_dashboard("dorgival.netto", period_days=30)

    assert [subject["subject_key"] for subject in dashboard["subjects"]] == ["MODELAGEM_DE_DADOS"]
    assert dashboard["totals"]["academic_interactions"] == 1
    assert dashboard["totals"]["students"] == 1


def test_student_report_data_is_derived_from_persisted_academic_history(monkeypatch, tmp_path):
    learning_store.init_learning_store(tmp_path / "learning.sqlite3")
    student = _seed_student(
        "lucasllira87",
        "Lucas",
        "MODELAGEM_DE_DADOS",
        [
            {"question": "O que e entidade?", "dok": 1, "confidence": 0.8, "theme": "Entidades"},
            {"question": "Modele um relacionamento N para N", "dok": 3, "confidence": 0.7, "theme": "Relacionamentos"},
        ],
    )
    monkeypatch.setattr(
        "app.services.professor_service.get_professor_subject_refs",
        lambda user_id: [{"raw_subject": "MODELAGEM_DE_DADOS", "subject_key": "MODELAGEM_DE_DADOS", "display_name": "Modelagem De Dados", "sigaa_code": None, "class_section": None}],
    )

    report = LearningAnalyticsService().build_student_report_data(
        "dorgival.netto",
        "MODELAGEM_DE_DADOS",
        student["profile_id"],
        period_days=30,
    )

    assert report["student"]["profile_id"] == student["profile_id"]
    assert report["subject"]["subject_key"] == "MODELAGEM_DE_DADOS"
    assert report["evidence"]["source_interaction_count"] == 2
    assert report["dok_distribution"] == {"1": 1, "2": 0, "3": 1, "4": 0}
    assert report["dok_trend"][-1]["dok_level"] == 3
    assert report["themes"][0]["theme"] in {"Entidades", "Relacionamentos"}
    assert report["cognitive_profile"]["total_interactions"] == 2
    assert report["alerts"]


def test_student_report_rejects_subject_outside_teacher_scope(monkeypatch, tmp_path):
    learning_store.init_learning_store(tmp_path / "learning.sqlite3")
    student = _seed_student(
        "ana",
        "Ana",
        "BANCO_DE_DADOS",
        [{"question": "O que e SQL?", "dok": 1, "confidence": 0.8, "theme": "SQL"}],
    )
    monkeypatch.setattr(
        "app.services.professor_service.get_professor_subject_refs",
        lambda user_id: [{"raw_subject": "MODELAGEM_DE_DADOS", "subject_key": "MODELAGEM_DE_DADOS", "display_name": "Modelagem De Dados", "sigaa_code": None, "class_section": None}],
    )

    try:
        LearningAnalyticsService().build_student_report_data(
            "dorgival.netto",
            "BANCO_DE_DADOS",
            student["profile_id"],
        )
    except PermissionError:
        return

    raise AssertionError("expected PermissionError for unauthorized subject")
```

- [ ] **Step 2: Run aggregation tests and verify failure**

Run: `python -m pytest apps/api/test_learning_analytics_service.py -q`

Expected: FAIL because `learning_analytics_service.py` does not exist.

- [ ] **Step 3: Implement service skeleton and deterministic aggregations**

Create `apps/api/app/services/learning_analytics_service.py`:

```python
"""Pedagogical Analytics V1 calculations from persisted learning evidence."""
from __future__ import annotations

from collections import Counter, defaultdict
import json
import time
import uuid

from app.config import ADMIN_USER
from app.services import learning_store
from app.services import professor_service
from app.services.subject_resolver import resolve_subject, same_subject


ANALYTICS_VERSION = "pedagogical_analytics_v1"
VALID_PERIODS = {7, 30, 90}


class LearningAnalyticsService:
    def _period_bounds(self, period_days: int) -> tuple[float, float]:
        days = period_days if period_days in VALID_PERIODS else 30
        period_end = time.time()
        return period_end - (days * 86400), period_end

    def _is_admin(self, user_id: str) -> bool:
        return user_id == "admin" or user_id.lower() == (ADMIN_USER or "").lower()

    def get_authorized_subjects(self, user_id: str) -> list[dict]:
        if self._is_admin(user_id):
            subjects = []
            for interaction in learning_store.list_academic_interactions(limit=None):
                resolved = resolve_subject(interaction.get("subject") or "")
                if resolved.subject_key:
                    subjects.append(resolved.raw_subject)
            return [
                {
                    "raw_subject": subject.raw_subject,
                    "subject_key": subject.subject_key,
                    "display_name": subject.display_name,
                    "sigaa_code": subject.sigaa_code,
                    "class_section": subject.class_section,
                }
                for subject in {resolve_subject(raw).subject_key: resolve_subject(raw) for raw in subjects}.values()
            ]
        return professor_service.get_professor_subject_refs(user_id)

    def _require_subject(self, user_id: str, subject_key: str) -> dict:
        requested = resolve_subject(subject_key)
        for subject in self.get_authorized_subjects(user_id):
            if same_subject(subject["subject_key"], requested.subject_key):
                return subject
        raise PermissionError("Sem acesso a esta materia")

    def _subject_interactions(self, subject_key: str, period_days: int) -> list[dict]:
        period_start, period_end = self._period_bounds(period_days)
        rows = []
        for interaction in learning_store.list_academic_interactions(limit=None):
            if not same_subject(interaction.get("subject") or "", subject_key):
                continue
            timestamp = float(interaction.get("timestamp") or 0)
            if period_start <= timestamp <= period_end:
                rows.append(interaction)
        return rows

    def _student_rows_by_profile(self) -> dict[str, dict]:
        return {
            student["profile_id"]: student
            for student in learning_store.list_students_with_academic_evidence()
        }

    def build_dashboard(self, user_id: str, period_days: int = 30) -> dict:
        subjects = self.get_authorized_subjects(user_id)
        subject_summaries = []
        total_interactions = 0
        profile_ids: set[str] = set()
        for subject in subjects:
            interactions = self._subject_interactions(subject["subject_key"], period_days)
            total_interactions += len(interactions)
            profile_ids.update(interaction["profile_id"] for interaction in interactions)
            subject_summaries.append(self._subject_summary(subject, interactions))
        return {
            "analytics_version": ANALYTICS_VERSION,
            "period_days": period_days if period_days in VALID_PERIODS else 30,
            "totals": {
                "subjects": len(subject_summaries),
                "students": len(profile_ids),
                "academic_interactions": total_interactions,
            },
            "subjects": subject_summaries,
            "generated_at": time.time(),
        }

    def _subject_summary(self, subject: dict, interactions: list[dict]) -> dict:
        dok_counts = self._dok_distribution(interactions)
        profiles = {interaction["profile_id"] for interaction in interactions}
        themes = self._themes(interactions)[:5]
        return {
            "raw_subject": subject["raw_subject"],
            "subject_key": subject["subject_key"],
            "display_name": subject["display_name"],
            "academic_interactions": len(interactions),
            "students": len(profiles),
            "dok_distribution": dok_counts,
            "dominant_themes": themes,
            "last_interaction_at": max((row["timestamp"] for row in interactions), default=None),
        }

    def build_subject_analytics(self, user_id: str, subject_key: str, period_days: int = 30) -> dict:
        subject = self._require_subject(user_id, subject_key)
        interactions = self._subject_interactions(subject["subject_key"], period_days)
        return {
            "analytics_version": ANALYTICS_VERSION,
            "subject": subject,
            "period_days": period_days if period_days in VALID_PERIODS else 30,
            "academic_interactions": len(interactions),
            "students": len({row["profile_id"] for row in interactions}),
            "dok_distribution": self._dok_distribution(interactions),
            "themes": self._themes(interactions),
            "activity": self._activity(interactions),
            "generated_at": time.time(),
        }

    def list_subject_students(self, user_id: str, subject_key: str, period_days: int = 30) -> list[dict]:
        subject = self._require_subject(user_id, subject_key)
        interactions = self._subject_interactions(subject["subject_key"], period_days)
        students = self._student_rows_by_profile()
        by_profile: dict[str, list[dict]] = defaultdict(list)
        for interaction in interactions:
            by_profile[interaction["profile_id"]].append(interaction)
        result = []
        for profile_id, profile_interactions in by_profile.items():
            student = students.get(profile_id)
            if not student:
                continue
            result.append({
                "profile_id": profile_id,
                "student_id": student["student_id"],
                "name": student["name"],
                "academic_interactions": len(profile_interactions),
                "dok_distribution": self._dok_distribution(profile_interactions),
                "last_interaction_at": max(row["timestamp"] for row in profile_interactions),
            })
        return sorted(result, key=lambda item: (item["name"], item["student_id"]))

    def build_student_report_data(
        self,
        user_id: str,
        subject_key: str,
        profile_id: str,
        period_days: int = 30,
    ) -> dict:
        subject = self._require_subject(user_id, subject_key)
        student = learning_store.get_student_by_profile_id(profile_id)
        if student is None:
            raise LookupError("Estudante nao encontrado")
        interactions = [
            row
            for row in self._subject_interactions(subject["subject_key"], period_days)
            if row["profile_id"] == profile_id
        ]
        if not interactions:
            raise LookupError("Sem evidencias academicas para este estudante nesta materia")
        source_hash = learning_store.build_interaction_evidence_hash(interactions)
        return {
            "report_trace_id": str(uuid.uuid4()),
            "analytics_version": ANALYTICS_VERSION,
            "student": {
                "profile_id": student["profile_id"],
                "student_id": student["student_id"],
                "name": student["name"],
            },
            "subject": subject,
            "period_days": period_days if period_days in VALID_PERIODS else 30,
            "evidence": {
                "source_interaction_count": len(interactions),
                "source_interaction_hash": source_hash,
                "period_start": min(row["timestamp"] for row in interactions),
                "period_end": max(row["timestamp"] for row in interactions),
            },
            "dok_distribution": self._dok_distribution(interactions),
            "dok_trend": self._dok_trend(interactions),
            "themes": self._themes(interactions),
            "activity": self._activity(interactions),
            "cognitive_profile": self._cognitive_profile(interactions),
            "alerts": self._alerts(interactions),
        }

    def _dok_distribution(self, interactions: list[dict]) -> dict:
        counts = Counter(str(row["dok_level"]) for row in interactions)
        return {str(level): counts.get(str(level), 0) for level in range(1, 5)}

    def _dok_trend(self, interactions: list[dict]) -> list[dict]:
        return [
            {
                "interaction_id": row["interaction_id"],
                "timestamp": row["timestamp"],
                "dok_level": row["dok_level"],
                "dok_confidence": row["dok_confidence"],
                "theme": row.get("theme"),
            }
            for row in sorted(interactions, key=lambda item: (item["timestamp"], item["id"]))
        ]

    def _themes(self, interactions: list[dict]) -> list[dict]:
        grouped: dict[str, list[dict]] = defaultdict(list)
        for row in interactions:
            grouped[row.get("theme") or "Sem tema"].append(row)
        return sorted(
            [
                {
                    "theme": theme,
                    "count": len(rows),
                    "average_dok": round(sum(row["dok_level"] for row in rows) / len(rows), 2),
                    "average_confidence": round(sum(row["dok_confidence"] for row in rows) / len(rows), 3),
                }
                for theme, rows in grouped.items()
            ],
            key=lambda item: (-item["count"], item["theme"]),
        )

    def _activity(self, interactions: list[dict]) -> list[dict]:
        by_day: dict[str, list[dict]] = defaultdict(list)
        for row in interactions:
            day = time.strftime("%Y-%m-%d", time.localtime(float(row["timestamp"])))
            by_day[day].append(row)
        return [
            {"date": day, "academic_interactions": len(rows)}
            for day, rows in sorted(by_day.items())
        ]

    def _cognitive_profile(self, interactions: list[dict]) -> dict:
        total = len(interactions)
        average_dok = round(sum(row["dok_level"] for row in interactions) / total, 2) if total else 0
        high_dok = sum(1 for row in interactions if row["dok_level"] >= 3)
        low_dok = sum(1 for row in interactions if row["dok_level"] <= 1)
        return {
            "total_interactions": total,
            "average_dok": average_dok,
            "high_dok_ratio": round(high_dok / total, 3) if total else 0,
            "low_dok_ratio": round(low_dok / total, 3) if total else 0,
        }

    def _alerts(self, interactions: list[dict]) -> list[dict]:
        alerts = []
        distribution = self._dok_distribution(interactions)
        if int(distribution["1"]) > 0 and int(distribution["3"]) + int(distribution["4"]) > 0:
            alerts.append({
                "type": "mixed_dok_pattern",
                "severity": "medium",
                "message": "Historico combina duvidas de recuperacao direta com tarefas de maior complexidade.",
            })
        if any(float(row["dok_confidence"]) < 0.5 for row in interactions):
            alerts.append({
                "type": "low_classification_confidence",
                "severity": "low",
                "message": "Parte das evidencias possui baixa confianca de classificacao DOK.",
            })
        return alerts
```

- [ ] **Step 4: Run aggregation tests**

Run:

```bash
python -m pytest apps/api/test_learning_analytics_service.py apps/api/test_subject_resolver.py apps/api/test_professor_subject_scope.py -q
```

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add apps/api/app/services/learning_analytics_service.py apps/api/test_learning_analytics_service.py
git commit -m "feat: aggregate pedagogical analytics from persisted evidence"
```

