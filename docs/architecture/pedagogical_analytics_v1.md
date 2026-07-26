# Pedagogical Analytics V1

## Purpose

Pedagogical Analytics V1 gives teachers and admins a decision-support view over persisted academic learning evidence. It does not read live chat state and it does not expose analytics to students.

## Identity Model

`profile_id` is LumIA's permanent internal student identity. Institutional identifiers such as RA and SIGAA user IDs are attributes, not relational keys for analytics.

## Subject Resolution

Teacher SIGAA labels and student subject labels are resolved into `subject_key` through `subject_resolver.canonical_subject_key`. Example: `8103169_-_MODELAGEM_DE_DADOS_-_T02` and `MODELAGEM_DE_DADOS` both resolve to `MODELAGEM_DE_DADOS`.

No production code hardcodes a teacher, student, or discipline. The Dorgival/Modelagem case exists only as a regression case.

## Evidence Sources

Analytics uses only rows where `student_interactions.interaction_type = 'academic'` and `student_interactions.learning_eligible = 1`.

## Report Cache

`pedagogical_report_cache` stores derived reports keyed by `profile_id`, `subject_key`, period, analytics version, and source interaction hash. The cache is not a source of truth; it is rebuilt from persisted interactions.

In report cache helper usage, `period_start` may store stable normalized `period_days` as the requested-period discriminator for pedagogical reports while evidence min/max remains in `report_json`.

## LLM Summary

The LLM receives sanitized structured analytics JSON only. Raw chat history is not sent to the summary prompt.

## API

- `GET /analytics/dashboard`
- `GET /analytics/subjects`
- `GET /analytics/subjects/{subject_key}`
- `GET /analytics/subjects/{subject_key}/students`
- `GET /analytics/subjects/{subject_key}/students/{profile_id}/report`
- `POST /analytics/subjects/{subject_key}/students/{profile_id}/report/rebuild`

## Future Readiness

The service boundary keeps evidence, derived profiles, reports, and observability separate so Out-of-Order DOK, Semantic Recurrence, and the Pedagogical Intervention Engine can consume the same persisted evidence.
