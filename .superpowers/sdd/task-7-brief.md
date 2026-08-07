### Task 7: Report Cache Integration in LearningAnalyticsService

**Files:**
- Modify: `apps/api/app/services/learning_analytics_service.py`
- Test: `apps/api/test_learning_analytics_service.py`

**Interfaces:**
- Consumes:
  - `pedagogical_summary_service.generate_pedagogical_summary(report_data: dict) -> dict`
  - `learning_store.get_pedagogical_report_cache(...) -> dict | None`
  - `learning_store.save_pedagogical_report_cache(...) -> dict`
- Produces:
  - `LearningAnalyticsService.build_student_report(user_id: str, subject_key: str, profile_id: str, period_days: int = 30, force_rebuild: bool = False) -> dict`

- [ ] **Step 1: Add failing cache integration tests**

Append to `apps/api/test_learning_analytics_service.py`:

```python
def test_build_student_report_uses_cache_when_evidence_hash_matches(monkeypatch, tmp_path):
    learning_store.init_learning_store(tmp_path / "learning.sqlite3")
    student = _seed_student(
        "lucasllira87",
        "Lucas",
        "MODELAGEM_DE_DADOS",
        [{"question": "O que e entidade?", "dok": 1, "confidence": 0.8, "theme": "Entidades"}],
    )
    monkeypatch.setattr(
        "app.services.professor_service.get_professor_subject_refs",
        lambda user_id: [{"raw_subject": "MODELAGEM_DE_DADOS", "subject_key": "MODELAGEM_DE_DADOS", "display_name": "Modelagem De Dados", "sigaa_code": None, "class_section": None}],
    )
    calls = []
    monkeypatch.setattr(
        "app.services.pedagogical_summary_service.generate_pedagogical_summary",
        lambda report_data: calls.append(report_data) or {
            "summary_text": "Resumo gerado",
            "summary_model": "test-model",
            "summary_prompt_version": "pedagogical_summary_prompt_v1",
            "summary_prompt_hash": "prompt-hash",
            "status": "success",
            "error_message": None,
        },
    )

    service = LearningAnalyticsService()
    first = service.build_student_report("dorgival.netto", "MODELAGEM_DE_DADOS", student["profile_id"])
    second = service.build_student_report("dorgival.netto", "MODELAGEM_DE_DADOS", student["profile_id"])

    assert first["cache_status"] == "miss"
    assert second["cache_status"] == "hit"
    assert second["summary"]["summary_text"] == "Resumo gerado"
    assert len(calls) == 1


def test_force_rebuild_bypasses_valid_report_cache(monkeypatch, tmp_path):
    learning_store.init_learning_store(tmp_path / "learning.sqlite3")
    student = _seed_student(
        "lucasllira87",
        "Lucas",
        "MODELAGEM_DE_DADOS",
        [{"question": "O que e entidade?", "dok": 1, "confidence": 0.8, "theme": "Entidades"}],
    )
    monkeypatch.setattr(
        "app.services.professor_service.get_professor_subject_refs",
        lambda user_id: [{"raw_subject": "MODELAGEM_DE_DADOS", "subject_key": "MODELAGEM_DE_DADOS", "display_name": "Modelagem De Dados", "sigaa_code": None, "class_section": None}],
    )
    calls = []
    monkeypatch.setattr(
        "app.services.pedagogical_summary_service.generate_pedagogical_summary",
        lambda report_data: calls.append(report_data) or {
            "summary_text": f"Resumo {len(calls)}",
            "summary_model": "test-model",
            "summary_prompt_version": "pedagogical_summary_prompt_v1",
            "summary_prompt_hash": "prompt-hash",
            "status": "success",
            "error_message": None,
        },
    )

    service = LearningAnalyticsService()
    service.build_student_report("dorgival.netto", "MODELAGEM_DE_DADOS", student["profile_id"])
    rebuilt = service.build_student_report(
        "dorgival.netto",
        "MODELAGEM_DE_DADOS",
        student["profile_id"],
        force_rebuild=True,
    )

    assert rebuilt["cache_status"] == "rebuilt"
    assert rebuilt["summary"]["summary_text"] == "Resumo 2"
    assert len(calls) == 2
```

- [ ] **Step 2: Run integration tests and verify failure**

Run: `python -m pytest apps/api/test_learning_analytics_service.py -q`

Expected: FAIL because `build_student_report` does not exist.

- [ ] **Step 3: Implement cached report building**

Modify `learning_analytics_service.py`:

```python
import json
from app.services import pedagogical_summary_service
```

Add method:

```python
    def build_student_report(
        self,
        user_id: str,
        subject_key: str,
        profile_id: str,
        period_days: int = 30,
        force_rebuild: bool = False,
    ) -> dict:
        report_data = self.build_student_report_data(user_id, subject_key, profile_id, period_days)
        evidence = report_data["evidence"]
        period_start = evidence["period_start"]
        period_end = evidence["period_end"]
        source_hash = evidence["source_interaction_hash"]

        if not force_rebuild:
            cached = learning_store.get_pedagogical_report_cache(
                profile_id=profile_id,
                subject_key=report_data["subject"]["subject_key"],
                period_start=period_start,
                period_end=period_end,
                analytics_version=ANALYTICS_VERSION,
                source_interaction_hash=source_hash,
            )
            if cached is not None:
                cached_report = json.loads(cached["report_json"])
                cached_report["summary"] = {
                    "summary_text": cached["summary_text"],
                    "summary_model": cached["summary_model"],
                    "summary_prompt_version": cached["summary_prompt_version"],
                    "summary_prompt_hash": cached["summary_prompt_hash"],
                    "status": cached["status"],
                    "error_message": cached["error_message"],
                }
                cached_report["cache_status"] = "hit"
                cached_report["generated_at"] = cached["generated_at"]
                return cached_report

        summary = pedagogical_summary_service.generate_pedagogical_summary(report_data)
        cache_status = "rebuilt" if force_rebuild else "miss"
        status = "success" if summary["status"] == "success" else "llm_error"
        learning_store.save_pedagogical_report_cache(
            profile_id=profile_id,
            student_id=report_data["student"]["student_id"],
            subject_key=report_data["subject"]["subject_key"],
            display_name=report_data["subject"]["display_name"],
            period_start=period_start,
            period_end=period_end,
            analytics_version=ANALYTICS_VERSION,
            source_interaction_count=evidence["source_interaction_count"],
            source_interaction_hash=source_hash,
            report=report_data,
            summary_text=summary["summary_text"],
            summary_model=summary["summary_model"],
            summary_prompt_version=summary["summary_prompt_version"],
            summary_prompt_hash=summary["summary_prompt_hash"],
            trace_id=report_data["report_trace_id"],
            status=status,
            error_message=summary["error_message"],
        )
        report_data["summary"] = summary
        report_data["cache_status"] = cache_status
        report_data["generated_at"] = time.time()
        return report_data
```

- [ ] **Step 4: Run analytics and cache tests**

Run:

```bash
python -m pytest apps/api/test_learning_analytics_service.py apps/api/test_pedagogical_report_cache.py apps/api/test_pedagogical_summary_service.py -q
```

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add apps/api/app/services/learning_analytics_service.py apps/api/test_learning_analytics_service.py
git commit -m "feat: cache pedagogical analytics reports by evidence hash"
```

