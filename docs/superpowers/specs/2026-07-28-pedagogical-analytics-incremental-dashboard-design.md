# Pedagogical Analytics Incremental Dashboard Design

## Goal

Deliver the next LumIA pedagogical analytics increment in small, testable
vertical slices. The first slice improves the general dashboard and discipline
analytics. Later slices expose student lists and individual reports using the
backend analytics service that already exists.

## Current Repository State

The repository already contains Pedagogical Analytics V1 foundations:

- `LearningAnalyticsService` calculates dashboard, discipline analytics,
  student lists, and student reports from persisted academic evidence.
- `/analytics/dashboard` and `/analytics/subjects/{subject_ref}` are exposed.
- student-level analytics methods exist in the service, but public routes under
  `/analytics/subjects/{subject_ref}/students...` currently return `404`.
- the frontend `/analytics` page currently renders dashboard and discipline
  analytics, but not student tables or individual reports.

This increment must work with the current dirty worktree without reverting
unrelated local edits.

## Non-Goals

Do not implement these now:

- Out-of-Order DOK;
- Learning Gaps;
- Semantic Recurrence;
- Pedagogical Intervention Engine;
- complex heatmaps;
- comparisons between students;
- advanced institutional dashboards.

## Delivery Strategy

Deliver in vertical slices. Each slice should have backend tests where data
contracts change and a frontend build check when UI changes.

All implementation must be developed with TDD: write or update the failing test
for the expected behavior first, run it to confirm the failure, implement the
smallest production change, and rerun the focused test before broad
verification.

### Slice 1: Dashboard Geral and Analytics da Disciplina

Improve the existing dashboard and discipline view without enabling individual
student reports yet.

Dashboard cards:

- total students;
- total academic interactions;
- total authorized disciplines;
- dominant DOK for the selected scope;
- average classification confidence.

Discipline selector:

- show only authorized disciplines;
- load discipline analytics automatically when the selected discipline changes;
- keep using `subject_ref` so SIGAA class sections remain distinguishable.

Discipline summary:

- number of students;
- number of questions/interactions;
- DOK distribution;
- average confidence.

DOK distribution must be teacher-readable. The UI must not show only `DOK 2`.
It should show a pedagogical label, description, and numeric level, for example:

```text
Predominancia
Aplicacao de conceitos
(DOK 2)
```

Use simple bars or compact rows. Do not introduce complex charts for this slice.

Empty state:

```text
Ainda nao existem evidencias suficientes para gerar um relatorio pedagogico confiavel.
```

Show this instead of empty charts when evidence is insufficient.

### Slice 2: Lista de Estudantes

Reactivate and expose the subject student list endpoint:

```text
GET /analytics/subjects/{subject_ref}/students
```

The endpoint must enforce the same teacher/admin authorization as discipline
analytics.

The table columns are:

- name;
- question count;
- dominant DOK with label and level;
- average confidence;
- last activity;
- `Abrir relatorio` action.

This slice should not generate LLM summaries automatically while browsing the
table.

### Slice 3: Relatorio Individual

Reactivate individual report routes:

```text
GET /analytics/subjects/{subject_ref}/students/{profile_id}/report
POST /analytics/subjects/{subject_ref}/students/{profile_id}/report/rebuild
```

The individual report can be implemented as a route or a focused panel. It must
show:

- information block: student name, discipline, period;
- cognitive profile: dominant DOK, average DOK, DOK distribution;
- themes table: theme, question count, visual down indicator;
- pedagogical summary as the largest component;
- alerts;
- simple timeline;
- confidence section.

The pedagogical summary is the primary teaching artifact. The professor should
be able to open a student and read the summary first.

### Slice 4: Timeline

Timeline entries stay simple:

```text
15/07
Pergunta
|
DOK 2
|
Confianca 84%
|
Tema
```

Do not add complex interaction graphs or comparative timelines.

### Slice 5: Confidence

Show confidence as a first-class metric:

```text
Alta confianca
92%

Media
74%

Baixa
31%
```

Confidence should appear in dashboard/discipline/student contexts where the
backend has enough evidence to compute it.

## Data Contracts

Prefer extending existing analytics payloads instead of adding parallel
frontend-only calculations.

Backend additions should be owned by `LearningAnalyticsService`, not route
handlers. Candidate fields:

- `average_confidence`;
- `dominant_dok_label`;
- `dominant_dok_description`;
- student row `average_confidence`;
- report confidence buckets.

DOK labels:

- DOK 1: `Recuperacao`, `Lembranca e reconhecimento`;
- DOK 2: `Predominancia`, `Aplicacao de conceitos`;
- DOK 3: `Analise`, `Raciocinio estrategico`;
- DOK 4: `Extensao`, `Investigacao e sintese`.

Exact labels can be adjusted during implementation, but the UI must always show
description plus numeric level.

## Authorization

Keep the existing RBAC rules:

- students cannot access analytics;
- teachers only see authorized disciplines and related evidence;
- admins can see all disciplines;
- frontend hiding is not security.

Reactivated student endpoints must call the same authorization path as
discipline analytics.

## Error and Empty States

Use the insufficient-evidence message whenever there are too few interactions
to support a meaningful report or chart. Empty UI must not display zero-filled
charts as if they were meaningful evidence.

Route errors:

- forbidden scope returns `403`;
- missing student or evidence returns `404`;
- invalid path components return `400`;
- unexpected analytics errors return `500` with a generic message.

## Async Work Breakdown

After Slice 1 defines the shared labels and confidence fields, the work can be
parallelized:

- Backend A: dashboard/discipline confidence and DOK label fields.
- Backend B: student list and report routes.
- Frontend A: dashboard cards, discipline selector, DOK rows, empty states.
- Frontend B: student table and report navigation.
- Frontend C: individual report, summary, alerts, timeline, confidence.
- QA/Docs: route tests, frontend build, architecture notes.

Frontend student work depends on Backend B contracts. Dashboard and discipline
frontend work can start after Backend A contracts are available.

## Testing Strategy

Backend:

- dashboard includes total students, interactions, disciplines, dominant DOK,
  and average confidence;
- discipline analytics includes students, questions, DOK distribution, and
  average confidence;
- DOK label helpers return description plus numeric level;
- student endpoints remain forbidden for students;
- reactivated student endpoints enforce teacher scope.

Frontend:

- `/analytics` renders all five top cards;
- discipline changes trigger automatic analytics loading;
- DOK rows show label, description, and level;
- empty state replaces empty charts;
- student table and report views render from mocked API data when those slices
  are implemented.

Verification commands:

```bash
python -m pytest apps/api/test_learning_analytics_service.py apps/api/test_pedagogical_analytics_routes.py -q
npm --prefix apps/web run build
```

## Acceptance Criteria

- The dashboard gives a teacher immediate scope-level counts and confidence.
- The discipline view communicates DOK in pedagogical language, not only
  numeric levels.
- Student list and individual report work are explicitly staged after the
  dashboard/discipline slice.
- Empty states avoid misleading charts when evidence is insufficient.
- All implementation remains inside the existing analytics architecture.
