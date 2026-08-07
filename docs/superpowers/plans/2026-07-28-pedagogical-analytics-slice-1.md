# Pedagogical Analytics Slice 1 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Implement Slice 1 of the incremental analytics design: dashboard cards, automatic discipline analytics, teacher-readable DOK distribution, average confidence, and insufficient-evidence empty states.

**Architecture:** Keep all analytics calculations in `LearningAnalyticsService` and expose them through the existing `/analytics/dashboard` and `/analytics/subjects/{subject_ref}` routes. The frontend consumes the extended payloads from `api.ts` and renders compact, low-noise components without enabling student reports yet.

**Tech Stack:** FastAPI, pytest, React, TypeScript, Vite, shadcn/ui, lucide-react.

## Global Constraints

- Use TDD for behavior changes: failing focused test first, minimal implementation second, focused verification third.
- Do not reactivate student report routes in Slice 1.
- Do not implement Out-of-Order DOK, Learning Gaps, Semantic Recurrence, intervention engine, heatmaps, comparisons, or institutional dashboards.
- Do not revert unrelated dirty worktree changes.
- Keep business calculations out of route handlers and frontend components.
- Use `subject_ref` for discipline selection.

---

### Task 1: Backend Dashboard and Discipline Metrics

**Files:**
- Modify: `apps/api/test_learning_analytics_service.py`
- Modify: `apps/api/app/services/learning_analytics_service.py`

**Interfaces:**
- Produces:
  - `average_confidence: float | None` on dashboard subject summaries and subject analytics.
  - `dominant_dok_label: str | None` and `dominant_dok_description: str | None` on dashboard subject summaries and subject analytics.
  - dashboard `totals.dominant_dok_level`, `totals.dominant_dok_label`, `totals.dominant_dok_description`, and `totals.average_confidence`.

- [ ] **Step 1: Write failing backend test**

Add or update a focused test in `apps/api/test_learning_analytics_service.py` asserting that dashboard totals and discipline analytics expose average confidence and DOK metadata.

- [ ] **Step 2: Verify RED**

Run:

```bash
python -m pytest apps/api/test_learning_analytics_service.py -q
```

Expected: fail because the new fields are missing.

- [ ] **Step 3: Implement minimal backend metrics**

Add helper methods in `LearningAnalyticsService`:

```python
def _average_confidence(self, interactions: list[dict]) -> float | None:
    if not interactions:
        return None
    return round(sum(float(row["dok_confidence"]) for row in interactions) / len(interactions), 3)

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
    return {"dominant_dok_label": label, "dominant_dok_description": description}
```

Use those helpers in dashboard totals, subject summaries, and subject analytics.

- [ ] **Step 4: Verify GREEN**

Run:

```bash
python -m pytest apps/api/test_learning_analytics_service.py -q
```

Expected: pass.

### Task 2: Backend Route Contract Coverage

**Files:**
- Modify: `apps/api/test_pedagogical_analytics_routes.py`

**Interfaces:**
- Consumes Task 1 fields through existing routes.

- [ ] **Step 1: Write failing route test**

Add assertions that `/analytics/dashboard` returns the new total fields and that `/analytics/subjects/{subject_ref}` returns discipline `average_confidence`.

- [ ] **Step 2: Verify route tests**

Run:

```bash
python -m pytest apps/api/test_pedagogical_analytics_routes.py -q
```

Expected: pass after Task 1.

### Task 3: Frontend Types and DOK Distribution Component

**Files:**
- Modify: `apps/web/src/lib/api.ts`
- Modify: `apps/web/src/components/analytics/DOKDistribution.tsx`

**Interfaces:**
- Consumes backend DOK metadata and confidence fields.
- Produces a simple row/bar distribution that shows label, description, and `(DOK n)`.

- [ ] **Step 1: Update TypeScript contracts**

Add optional fields to `AnalyticsDashboard`, `AnalyticsSubject`, and `SubjectAnalytics`:

```typescript
average_confidence?: number | null;
dominant_dok_label?: string | null;
dominant_dok_description?: string | null;
```

Add matching optional fields under `AnalyticsDashboard["totals"]`.

- [ ] **Step 2: Replace chart-only DOK rendering**

Update `DOKDistribution` so it renders compact rows for levels 1-4 with fixed local labels and proportional bars. Keep the component usable with only a distribution object.

- [ ] **Step 3: Verify frontend build**

Run:

```bash
npm --prefix apps/web run build
```

Expected: pass.

### Task 4: Frontend Dashboard and Discipline View

**Files:**
- Modify: `apps/web/src/pages/Analytics.tsx`

**Interfaces:**
- Consumes Task 3 types/components.
- Produces five top cards and insufficient-evidence empty state.

- [ ] **Step 1: Render the five top cards**

Cards:

- total students;
- total academic interactions;
- total authorized disciplines;
- dominant DOK with description;
- average confidence percentage.

- [ ] **Step 2: Render discipline summary metrics**

Show students, questions/interactions, dominant DOK, and confidence average for the selected discipline.

- [ ] **Step 3: Render insufficient-evidence state**

When the selected aggregate has no interactions, show:

```text
Ainda nao existem evidencias suficientes para gerar um relatorio pedagogico confiavel.
```

Do not show empty DOK or activity charts for that aggregate.

- [ ] **Step 4: Verify frontend build**

Run:

```bash
npm --prefix apps/web run build
```

Expected: pass.

### Task 5: Focused Verification

**Files:**
- No production edits unless verification finds a failure.

- [ ] **Step 1: Run focused backend tests**

```bash
python -m pytest apps/api/test_learning_analytics_service.py apps/api/test_pedagogical_analytics_routes.py -q
```

- [ ] **Step 2: Run frontend build**

```bash
npm --prefix apps/web run build
```

- [ ] **Step 3: Inspect diff**

```bash
git diff -- apps/api/app/services/learning_analytics_service.py apps/api/test_learning_analytics_service.py apps/api/test_pedagogical_analytics_routes.py apps/web/src/lib/api.ts apps/web/src/components/analytics/DOKDistribution.tsx apps/web/src/pages/Analytics.tsx docs/superpowers/plans/2026-07-28-pedagogical-analytics-slice-1.md
```
