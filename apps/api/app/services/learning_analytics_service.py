"""Pedagogical Analytics V1 calculations from persisted learning evidence."""
from __future__ import annotations

from collections import Counter, defaultdict
import json
import time
import uuid

from app.config import ADMIN_USER
from app.services import learning_store
from app.services import pedagogical_summary_service
from app.services import professor_service
from app.services.cognitive_progression_service import analyze_cognitive_progression
from app.services.subject_resolver import dedupe_subjects, resolve_subject, same_subject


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
        if self._is_admin(user_id) or user_id.lower() in professor_service.PROFESSOR_DEV_IDS:
            from app.services.rag_service import get_all_subjects_in_system
            subjects = get_all_subjects_in_system()
            for interaction in learning_store.list_academic_interactions(limit=None):
                resolved = resolve_subject(interaction.get("subject") or "")
                if resolved.subject_key:
                    subjects.append(resolved.raw_subject)
            return [
                {
                    "raw_subject": subject.raw_subject,
                    "subject_key": subject.subject_key,
                    "subject_ref": subject.subject_ref,
                    "display_name": subject.display_name,
                    "sigaa_code": subject.sigaa_code,
                    "class_section": subject.class_section,
                }
                for subject in dedupe_subjects(subjects)
            ]
        return professor_service.get_professor_subject_refs(user_id)

    def _require_subject(self, user_id: str, subject_ref: str) -> dict:
        subjects = self.get_authorized_subjects(user_id)
        for subject in subjects:
            if subject.get("subject_ref", subject["subject_key"]) == subject_ref:
                return subject

        matching_subjects = [
            subject
            for subject in subjects
            if same_subject(subject.get("raw_subject") or subject["subject_key"], subject_ref)
        ]
        if len(matching_subjects) == 1:
            return matching_subjects[0]
        if len(matching_subjects) > 1:
            raise PermissionError("Selecione uma turma especifica para esta materia")
        raise PermissionError("Sem acesso a esta materia")

    def _subject_interactions(
        self,
        subject: dict,
        period_days: int,
        respect_sigaa_scope: bool = True,
        period_bounds: tuple[float, float] | None = None,
    ) -> list[dict]:
        period_start, period_end = period_bounds or self._period_bounds(period_days)
        subject_resolution = resolve_subject(subject.get("raw_subject") or subject["subject_key"])
        sigaa_code = subject.get("sigaa_code") or subject_resolution.sigaa_code
        class_section = subject.get("class_section") or subject_resolution.class_section
        rows = []
        for interaction in learning_store.list_academic_interactions(limit=None):
            interaction_resolution = resolve_subject(interaction.get("subject") or "")
            if not same_subject(
                interaction.get("subject") or "",
                subject.get("raw_subject") or subject["subject_key"],
            ):
                continue
            if respect_sigaa_scope and (
                interaction_resolution.sigaa_code != sigaa_code
                or interaction_resolution.class_section != class_section
            ):
                # Unqualified legacy rows cannot be attributed to a specific class.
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
        all_interactions = []
        total_interactions = 0
        profile_ids: set[str] = set()
        for subject in subjects:
            interactions = self._subject_interactions(
                subject,
                period_days,
                respect_sigaa_scope=True,
            )
            all_interactions.extend(interactions)
            total_interactions += len(interactions)
            profile_ids.update(interaction["profile_id"] for interaction in interactions)
            subject_summaries.append(self._subject_summary(subject, interactions, period_days))
        subject_summaries.sort(
            key=lambda item: (
                -int(item.get("academic_interactions") or 0),
                item.get("display_name") or item.get("subject_key") or "",
            )
        )
        return {
            "analytics_version": ANALYTICS_VERSION,
            "period_days": period_days if period_days in VALID_PERIODS else 30,
            "totals": {
                "subjects": len(subject_summaries),
                "students": len(profile_ids),
                "academic_interactions": total_interactions,
                "average_confidence": self._average_confidence(all_interactions),
                "dominant_dok_level": self._cognitive_progression(all_interactions)["dominant_level"],
                **self._dok_metadata(self._cognitive_progression(all_interactions)["dominant_level"]),
            },
            "subjects": subject_summaries,
            "generated_at": time.time(),
        }

    def _subject_summary(self, subject: dict, interactions: list[dict], period_days: int) -> dict:
        dok_counts = self._dok_distribution(interactions)
        cognitive = self._cognitive_progression(interactions)
        profiles = {interaction["profile_id"] for interaction in interactions}
        themes = self._themes(interactions)[:5]
        return {
            "raw_subject": subject["raw_subject"],
            "subject_key": subject["subject_key"],
            "subject_ref": subject.get("subject_ref", subject["subject_key"]),
            "display_name": subject["display_name"],
            "sigaa_code": subject.get("sigaa_code"),
            "class_section": subject.get("class_section"),
            "academic_interactions": len(interactions),
            "students": len(profiles),
            "dok_distribution": dok_counts,
            "dok_percentages": cognitive["percentages"],
            "dominant_dok_level": cognitive["dominant_level"],
            **self._dok_metadata(cognitive["dominant_level"]),
            "average_confidence": self._average_confidence(interactions),
            "cognitive_progression": cognitive,
            "dominant_themes": themes,
            "last_interaction_at": max((row["timestamp"] for row in interactions), default=None),
            "activity_metrics": self._activity_metrics(interactions, period_days),
        }

    def build_subject_analytics(self, user_id: str, subject_ref: str, period_days: int = 30) -> dict:
        subject = self._require_subject(user_id, subject_ref)
        interactions = self._subject_interactions(
            subject,
            period_days,
            respect_sigaa_scope=True,
        )
        return {
            "analytics_version": ANALYTICS_VERSION,
            "subject": subject,
            "period_days": period_days if period_days in VALID_PERIODS else 30,
            "academic_interactions": len(interactions),
            "students": len({row["profile_id"] for row in interactions}),
            "dok_distribution": self._dok_distribution(interactions),
            "dok_percentages": self._cognitive_progression(interactions)["percentages"],
            "dominant_dok_level": self._cognitive_progression(interactions)["dominant_level"],
            **self._dok_metadata(self._cognitive_progression(interactions)["dominant_level"]),
            "average_confidence": self._average_confidence(interactions),
            "cognitive_progression": self._cognitive_progression(interactions),
            "themes": self._themes(interactions),
            "activity": self._activity(interactions),
            "activity_metrics": self._activity_metrics(interactions, period_days),
            "dok_timeline": self._dok_timeline(interactions),
            "student_dok_history": self._student_dok_history(interactions),
            "alerts": self._alerts(interactions),
            "question_evidence": self._question_evidence(interactions, limit=30),
            "generated_at": time.time(),
        }

    def list_subject_students(self, user_id: str, subject_ref: str, period_days: int = 30) -> list[dict]:
        subject = self._require_subject(user_id, subject_ref)
        interactions = self._subject_interactions(
            subject,
            period_days,
            respect_sigaa_scope=True,
        )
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
        subject_ref: str,
        profile_id: str,
        period_days: int = 30,
        period_bounds: tuple[float, float] | None = None,
    ) -> dict:
        subject = self._require_subject(user_id, subject_ref)
        student = learning_store.get_student_by_profile_id(profile_id)
        if student is None:
            raise LookupError("Estudante nao encontrado")
        interactions = [
            row
            for row in self._subject_interactions(
                subject,
                period_days,
                respect_sigaa_scope=True,
                period_bounds=period_bounds,
            )
            if row["profile_id"] == profile_id
        ]
        if not interactions:
            raise LookupError("Sem evidencias academicas para este estudante nesta materia")
        source_hash = learning_store.build_interaction_evidence_hash(interactions)
        cognitive = self._cognitive_progression(interactions)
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
            "dok_percentages": cognitive["percentages"],
            "dominant_dok_level": cognitive["dominant_level"],
            "cognitive_progression": cognitive,
            "dok_trend": self._dok_trend(interactions),
            "themes": self._themes(interactions),
            "activity": self._activity(interactions),
            "activity_metrics": self._activity_metrics(interactions, period_days),
            "cognitive_profile": self._cognitive_profile(interactions),
            "alerts": self._alerts(interactions),
        }

    def build_student_report(
        self,
        user_id: str,
        subject_ref: str,
        profile_id: str,
        period_days: int = 30,
        force_rebuild: bool = False,
    ) -> dict:
        requested_period_bounds = self._period_bounds(period_days)
        report_data = self.build_student_report_data(
            user_id,
            subject_ref,
            profile_id,
            period_days,
            period_bounds=requested_period_bounds,
        )
        evidence = report_data["evidence"]
        cache_period_start = float(report_data["period_days"])
        cache_period_end = None
        source_hash = evidence["source_interaction_hash"]

        if not force_rebuild:
            cached = learning_store.get_pedagogical_report_cache(
                profile_id=profile_id,
                subject_key=report_data["subject"].get("subject_ref", report_data["subject"]["subject_key"]),
                period_start=cache_period_start,
                period_end=cache_period_end,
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
            subject_key=report_data["subject"].get("subject_ref", report_data["subject"]["subject_key"]),
            display_name=report_data["subject"]["display_name"],
            period_start=cache_period_start,
            period_end=cache_period_end,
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

    def _dok_distribution(self, interactions: list[dict]) -> dict:
        counts = Counter(str(row["dok_level"]) for row in interactions)
        return {str(level): counts.get(str(level), 0) for level in range(1, 5)}

    def _average_confidence(self, interactions: list[dict]) -> float | None:
        if not interactions:
            return None
        return round(
            sum(float(row["dok_confidence"]) for row in interactions) / len(interactions),
            3,
        )

    def _dok_metadata(self, level: int | None) -> dict:
        labels = {
            1: ("Recuperacao", "Lembranca e reconhecimento"),
            2: ("Predominancia", "Aplicacao de conceitos"),
            3: ("Analise", "Raciocinio estrategico"),
            4: ("Extensao", "Investigacao e sintese"),
        }
        if level not in labels:
            return {"dominant_dok_label": None, "dominant_dok_description": None}
        label, description = labels[level]
        return {
            "dominant_dok_label": label,
            "dominant_dok_description": description,
        }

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

    def _json_from_metric(self, metric: dict | None, field: str) -> dict:
        if not metric:
            return {}
        try:
            value = json.loads(metric.get(field) or "{}")
        except (TypeError, json.JSONDecodeError):
            return {}
        return value if isinstance(value, dict) else {}

    def _question_evidence(self, interactions: list[dict], limit: int = 30) -> list[dict]:
        metrics_by_trace_id = learning_store.list_pipeline_metrics_by_trace_ids([
            row.get("trace_id") for row in interactions if row.get("trace_id")
        ])
        evidence = []
        for row in sorted(
            interactions,
            key=lambda item: (item["timestamp"], item["id"]),
            reverse=True,
        )[:limit]:
            metric = metrics_by_trace_id.get(row.get("trace_id") or "")
            pipeline_times = self._json_from_metric(metric, "pipeline_times_json")
            processing_times = self._json_from_metric(metric, "processing_times_json")
            tokens = self._json_from_metric(metric, "tokens_json")
            classifier_metadata = self._json_from_metric(metric, "classifier_metadata_json")
            analysis_metadata = self._json_from_metric(metric, "analysis_metadata_json")
            rag = analysis_metadata.get("rag") if isinstance(analysis_metadata.get("rag"), dict) else {}
            evidence.append({
                "interaction_id": row["interaction_id"],
                "timestamp": float(row["timestamp"]),
                "question": row["question"],
                "discipline": row.get("subject"),
                "course_unit": row.get("course_unit"),
                "course_topic": row.get("theme"),
                "material_used": rag.get("sources"),
                "rag_sources": rag.get("sources") or [],
                "rag_retrieved_document_count": rag.get("retrieved_document_count"),
                "rag_top_score": rag.get("top_score"),
                "rag_evidence": rag.get("hits") or [],
                "theme": row.get("theme"),
                "dok_level": row["dok_level"],
                "dok_confidence": row["dok_confidence"],
                "dok_source": row.get("dok_source"),
                "dok_methodology_version": row.get("dok_methodology_version"),
                "dok_classifier_model": row.get("dok_classifier_model"),
                "dok_prompt_version": row.get("dok_prompt_version"),
                "dok_rationale": row.get("dok_rationale"),
                "evidence_intent": classifier_metadata.get("evidence_intent"),
                "evidence_sufficiency": classifier_metadata.get("evidence_sufficiency"),
                "evidence_rationale": classifier_metadata.get("evidence_rationale"),
                "pedagogical_strategy": classifier_metadata.get("pedagogical_strategy"),
                "evidence_version": classifier_metadata.get("evidence_version"),
                "dok_context_source": classifier_metadata.get("dok_context_source"),
                "dok_context_messages": classifier_metadata.get("dok_context_messages"),
                "lumia_version": row.get("lumia_version"),
                "answer_model": row.get("model"),
                "provider": classifier_metadata.get("dok_provider") or self._provider_from_source(row.get("dok_source")),
                "temperature": classifier_metadata.get("dok_temperature"),
                "trace_id": row.get("trace_id"),
                "classification_time_seconds": processing_times.get("dok_classification"),
                "total_response_time_seconds": pipeline_times.get("total"),
                "rag_retrieval_time_seconds": processing_times.get("retrieval"),
                "estimated_total_tokens": tokens.get("total_tokens"),
            })
        return evidence

    def _provider_from_source(self, source: str | None) -> str | None:
        labels = {
            "groq": "Groq",
            "heuristic": "Fallback",
            "legacy": "Legado",
            "test": "Teste",
        }
        return labels.get(source or "")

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
                    "last_access_at": max(row["timestamp"] for row in rows),
                    "dok_distribution": self._dok_distribution(rows),
                    "dok_percentages": self._cognitive_progression(rows)["percentages"],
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

    def _dok_timeline(self, interactions: list[dict]) -> list[dict]:
        by_day: dict[str, list[dict]] = defaultdict(list)
        for row in interactions:
            day = time.strftime("%Y-%m-%d", time.localtime(float(row["timestamp"])))
            by_day[day].append(row)
        return [
            {
                "date": day,
                "academic_interactions": len(rows),
                "average_dok": round(sum(row["dok_level"] for row in rows) / len(rows), 2),
                "average_confidence": round(sum(float(row["dok_confidence"]) for row in rows) / len(rows), 2),
                "dok_distribution": self._dok_distribution(rows),
            }
            for day, rows in sorted(by_day.items())
        ]

    def _student_dok_history(self, interactions: list[dict]) -> list[dict]:
        students = self._student_rows_by_profile()
        by_profile: dict[str, list[dict]] = defaultdict(list)
        for row in interactions:
            by_profile[row["profile_id"]].append(row)
        histories = []
        for profile_id, rows in by_profile.items():
            student = students.get(profile_id, {})
            histories.append({
                "profile_id": profile_id,
                "student_id": student.get("student_id") or rows[0]["student_id"],
                "student_name": student.get("name") or rows[0]["student_id"],
                "academic_interactions": len(rows),
                "average_dok": round(sum(row["dok_level"] for row in rows) / len(rows), 2),
                "average_confidence": round(sum(float(row["dok_confidence"]) for row in rows) / len(rows), 2),
                "dok_trend": self._dok_trend(rows),
            })
        return sorted(histories, key=lambda item: (-item["academic_interactions"], item["student_name"]))

    def _activity_metrics(self, interactions: list[dict], period_days: int) -> dict:
        timestamps = sorted(float(row["timestamp"]) for row in interactions)
        intervals = [
            timestamps[index] - timestamps[index - 1]
            for index in range(1, len(timestamps))
        ]
        return {
            "interaction_count": len(timestamps),
            "frequency_per_week": round(len(timestamps) * 7 / period_days, 2) if period_days else 0.0,
            "average_interval_hours": round(sum(intervals) / len(intervals) / 3600, 2) if intervals else None,
            "last_activity_at": timestamps[-1] if timestamps else None,
        }

    def _cognitive_progression(self, interactions: list[dict]) -> dict:
        ordered = sorted(interactions, key=lambda item: (item["timestamp"], item["id"]))
        analysis = analyze_cognitive_progression(ordered)
        label = {
            "upward": "progression",
            "stable": "stability",
            "downward": "regression",
        }.get(analysis["trend"], "insufficient_data")
        return {
            "label": label,
            "trend": analysis["trend"],
            "dominant_level": analysis["dominant_level"],
            "percentages": analysis["distribution"]["percentages"],
            "sample_size": analysis["sample_size"],
            "observations": analysis["observations"],
        }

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
            "dominant_dok_level": self._cognitive_progression(interactions)["dominant_level"],
            "dok_percentages": self._cognitive_progression(interactions)["percentages"],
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
