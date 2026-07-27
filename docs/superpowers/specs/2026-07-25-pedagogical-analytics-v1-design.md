# Pedagogical Analytics V1 Design

## Goal

Implement the LumIA Pedagogical Analytics V1 module for teachers and
administrators. The module supports pedagogical decision-making from persisted
learning evidence; it is not a student self-assessment feature.

## Non-Goals

- Do not change existing Chat public APIs.
- Do not change chat pipeline behavior.
- Do not modify `StudentInteractions` or `StudentLearningProfile` semantics.
- Do not implement Out-of-Order DOK, Semantic Recurrence, Learning Gaps, or the
  Pedagogical Intervention Engine.
- Do not give students access to Analytics.

## Architectural Principle

Analytics follows this evidence chain:

```text
Evidence
StudentInteractions

Inference
StudentLearningProfile

Teaching Analytics

Pedagogical Report

Frontend
```

`StudentInteractions` and `StudentLearningProfile` remain the only data sources
for Analytics V1. Pedagogical reports and summaries are derived artifacts and
must be fully rebuildable.

## Branch and Base

Development branch:

```text
feature/pedagogical-analytics-v1
```

The branch is based on `origin/main` after PR #5 was merged. The merged
architecture already provides SQLite persistence, profile-scoped evidence, DOK
classification provenance, academic/operational interaction semantics,
cognitive profile rebuild, pipeline observability, and modular chat pipeline
services.

## Data Sources

Analytics V1 reads:

- `students`
- `student_interactions`
- `student_learning_profiles`
- existing teacher/subject authorization data

Analytics V1 may add a report cache table, but the cache is never the source of
truth.

Only persisted academic and learning-eligible interactions feed pedagogical
analytics:

```sql
interaction_type = 'academic'
AND learning_eligible = 1
```

Operational interactions may appear in observability, but not in cognitive
analytics or reports.

## Subject Catalog and Discipline Resolver

The subject resolver must be generic for every teacher. It must not contain
hardcoded teacher ids, student ids, or discipline names in production code.

The project has a real naming mismatch between teacher and student subject
records. Dorgival Netto is a concrete validation case, not a special-case
implementation rule:

```text
Teacher: dorgival.netto
Teacher subject: 8103169_-_MODELAGEM_DE_DADOS_-_T02
Canonical key: MODELAGEM_DE_DADOS
Student subject: MODELAGEM_DE_DADOS
Example student: lucasllira87
```

Analytics V1 introduces a subject resolver with these concepts:

- `raw_subject`: original subject string from SIGAA, filesystem, or persisted
  interaction.
- `subject_key`: canonical subject key used for teacher/student matching.
- `display_name`: human-readable title.
- `teacher_subject_ref`: teacher-side raw subject reference when available.
- `student_subject_ref`: student-side raw subject reference when available.

Canonicalization rules:

- normalize accents;
- uppercase;
- replace spaces with underscores;
- remove leading SIGAA numeric code patterns such as `8103169_-_`;
- remove trailing class sections such as `_-_T02`;
- collapse repeated underscores;
- do not use loose substring matching.

Matching policy:

- if both sides have exact code/turma, use that exact identity;
- if only the teacher side has code/turma and the student side has the simple
  subject name, match through `subject_key`;
- never authorize analytics by arbitrary substring matching.

For V1, `subject_key` is the stable join key for analytics aggregation and RBAC
checks. Raw subject names remain preserved for display/debugging. The same
normalization must work for all teachers whose subjects include SIGAA code and
class-section prefixes/suffixes, not only for the Dorgival example.

## RBAC

Students have no access to Analytics endpoints or frontend routes.

Teachers:

- access only their authorized disciplines;
- see only students whose persisted interactions resolve to those disciplines;
- may request individual reports only for students with evidence in an
  authorized subject.

Administrators:

- have full analytics access across subjects and students.

Backend authorization is mandatory. Frontend hiding is only a UX aid and must
not be relied upon for access control.

For V1, the current teacher authorization service remains the authorization
source, but the design explicitly separates:

- teacher identity;
- raw teacher subject names;
- canonical `subject_key`;
- students and student evidence.

This keeps the implementation ready for a future relational teacher-subject
catalog.

## LearningAnalyticsService

Create `LearningAnalyticsService` as the only backend service responsible for
analytics calculations. Endpoints must not compute analytics directly.

Responsibilities:

- resolve authorized subjects for the requesting user;
- resolve raw subject names to `subject_key`;
- query persisted academic evidence;
- aggregate dashboard statistics;
- build discipline analytics;
- build student-level pedagogical reports;
- compute report source hashes;
- read/write report cache;
- prepare frontend API payloads.

The service must produce deterministic structured analytics from persisted
data. The only non-deterministic part of V1 is the LLM-generated teacher summary,
which is cached and tracked with provenance.

## Pedagogical Report

The individual pedagogical report contains:

### Identification

- `profile_id`
- `student_id`
- `subject_key`
- `subject_display_name`
- `teacher_subject_ref` when applicable
- `period_start`
- `period_end`

### Cognitive Profile

- DOK distribution;
- count by DOK;
- percentage by DOK;
- dominant DOK;
- average DOK.

### Cognitive Trend

- progression;
- stability;
- regression;
- recent trend label;
- explanation derived from persisted DOK history.

### Themes

- grouped question themes;
- frequency;
- last access;
- DOK distribution by theme.

### Activity

- interaction count;
- usage frequency;
- time between interactions;
- last activity.

### Pedagogical Summary

Generated by LLM with a dedicated prompt using only the structured analytics
JSON. The prompt must produce teacher-facing text with:

- strengths;
- recurring difficulties;
- observed cognitive patterns;
- pedagogical suggestions.

The LLM must not access the current chat conversation and must not query
`StudentInteractions` directly. It receives only the structured report payload
produced by `LearningAnalyticsService`.

If summary generation fails, the structured report remains available and the
summary status is returned as an error. The system must not fabricate a summary.

## Pedagogical Report Cache

V1 uses a persisted cache for pedagogical reports and LLM summaries.

The cache is invalidated by source evidence identity:

- `profile_id`
- `subject_key`
- `period_start`
- `period_end`
- `analytics_version`
- `source_interaction_count`
- `source_interaction_hash`

Suggested cache fields:

- `report_id`
- `profile_id`
- `student_id`
- `subject_key`
- `subject_display_name`
- `period_start`
- `period_end`
- `analytics_version`
- `source_interaction_count`
- `source_interaction_hash`
- `report_json`
- `summary_text`
- `summary_model`
- `summary_prompt_version`
- `summary_prompt_hash`
- `generated_at`
- `trace_id`
- `status`
- `error_message`

Cache behavior:

- if the current source hash matches a valid cache entry, return the cached
  report and cached LLM summary;
- if the source hash differs, rebuild the structured report, regenerate the LLM
  summary, and store a new cache entry;
- if the LLM fails, store/report the failure state without replacing evidence.

## Observability

Analytics V1 records:

- `trace_id`;
- analytics version;
- prompt version;
- prompt hash;
- model;
- generation time;
- cache hit/miss;
- status;
- error message when applicable.

Observability must not duplicate raw question/answer text beyond what already
exists as learning evidence. Metrics should identify the report operation and
its provenance.

## API Design

Add analytics-specific endpoints outside chat routes. Chat routes must not
produce analytics.

Planned endpoints:

```text
GET /analytics/dashboard
GET /analytics/subjects
GET /analytics/subjects/{subject_key}
GET /analytics/subjects/{subject_key}/students
GET /analytics/subjects/{subject_key}/students/{profile_id}/report
POST /analytics/subjects/{subject_key}/students/{profile_id}/report/rebuild
```

Endpoint roles:

- `/analytics/dashboard`: aggregate counts for authorized scope.
- `/analytics/subjects`: list authorized canonical subjects.
- `/analytics/subjects/{subject_key}`: discipline dashboard.
- `/analytics/subjects/{subject_key}/students`: students with evidence in that
  discipline.
- `/analytics/subjects/{subject_key}/students/{profile_id}/report`: individual
  report, using cache when valid.
- `/report/rebuild`: force refresh of cache and LLM summary for authorized
  users.

Existing `/admin/analytics` may remain for backward compatibility during V1,
but the new frontend `/analytics` must consume the new pedagogy-oriented
endpoints.

## Frontend Analytics

The existing `/analytics` page is replaced by the Pedagogical Analytics V1 UI.

The page is a teacher/admin decision-support surface, not a generic chart page.

Layout:

1. Scope header with role, period, cache status, and selected subject.
2. Dashboard overview:
   - number of students;
   - academic interactions;
   - general DOK distribution;
   - platform utilization;
   - authorized disciplines.
3. Discipline view:
   - student list;
   - discipline utilization;
   - DOK distribution;
   - discipline statistics.
4. Individual report:
   - student/profile identification;
   - period;
   - interaction count;
   - pedagogical summary as the main element;
   - cognitive profile;
   - DOK distribution;
   - dominant and average DOK;
   - cognitive trend;
   - activity metrics;
   - recurring themes;
   - alerts panel.

The UI should help a teacher quickly answer:

- who needs attention;
- what cognitive pattern is emerging;
- what topics recur;
- whether student activity is sufficient;
- what pedagogical action may be useful.

Required states:

- loading;
- error;
- empty;
- success;
- forbidden/no access.

The UI must be responsive, low-noise, accessible, and consistent with LumIA's
current visual language.

Reusable frontend components:

- `AnalyticsDashboardCard`;
- `DOKDistribution`;
- `ThemeAnalytics`;
- `ActivityTimeline`;
- `ActivityCard`;
- `PedagogicalSummary`;
- `AlertsPanel`;
- `StudentSelector`;
- `DisciplineSelector`.

All business logic remains in the backend.

## Testing Strategy

Backend tests:

- generic subject canonicalization for teacher and student subject names;
- Dorgival's Modelagem de Dados case as a regression fixture proving the
  generic resolver maps `8103169_-_MODELAGEM_DE_DADOS_-_T02` to
  `MODELAGEM_DE_DADOS`;
- RBAC denial for students;
- teacher restricted to authorized `subject_key`;
- admin full access;
- dashboard aggregation from persisted evidence only;
- discipline aggregation from persisted evidence only;
- individual report generation from persisted evidence only;
- report cache hit/miss by source hash;
- LLM summary prompt receives only structured analytics JSON;
- LLM failure keeps structured report available;
- endpoints do not compute analytics directly.

Frontend tests/build checks:

- `/analytics` loads the new UI;
- forbidden state for student;
- dashboard/discipline/report states render from mocked API data;
- empty state renders when no evidence exists;
- responsive layout does not overlap or clip important text.

Final verification:

```bash
python -m pytest apps/api -q
npm --prefix apps/api test
npm --prefix apps/web run build
```

## Documentation

Update architecture docs with:

- `LearningAnalyticsService`;
- subject catalog/resolver;
- Pedagogical Report cache;
- Analytics APIs;
- RBAC flow;
- frontend component model;
- LLM summary provenance;
- rebuild and invalidation flow.

## Acceptance Criteria

- Students cannot access Analytics.
- Teachers only see authorized disciplines and related student evidence.
- Any teacher can access analytics for authorized disciplines whose raw teacher
  subject resolves to the same `subject_key` as persisted student evidence.
- Dorgival Netto can access Modelagem de Dados analytics as a representative
  regression case where the teacher raw subject is
  `8103169_-_MODELAGEM_DE_DADOS_-_T02` and student evidence uses
  `MODELAGEM_DE_DADOS`.
- Analytics are derived exclusively from persisted `StudentInteractions` and
  `StudentLearningProfile`.
- Pedagogical Report cache is invalidated by evidence hash.
- LLM summary uses only structured Analytics JSON and records model/prompt
  provenance.
- Existing Chat APIs and pipeline behavior remain unchanged.
- `/analytics` is replaced with the new pedagogical decision-support interface.

## Implementation Notes

The implementation plan is `docs/superpowers/plans/2026-07-26-pedagogical-analytics-v1.md`.

The production subject resolver is generic. `dorgival.netto` and `MODELAGEM_DE_DADOS` are acceptance fixtures for the SIGAA naming mismatch, not special-case production logic.
