# Analytics DOK Traceability Panel Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Expose per-question DOK justification, persisted evidence, and classification metadata in the teacher/admin Analytics panel.

**Architecture:** Keep DOK classification and analytics calculations unchanged. Extend the existing subject analytics `question_evidence` payload with missing persisted metadata, then render the existing evidence in three explicit sections inside `QuestionEvidencePanel`.

**Tech Stack:** FastAPI/Python backend, pytest backend tests, React/TypeScript frontend, Vite build.

## Global Constraints

- Apply only to the teacher/admin Analytics experience.
- Do not change student chat messages.
- Do not change DOK classification rules.
- Do not change persisted DOK values.
- Do not change StudentInteractions.
- Do not change StudentLearningProfile.
- Do not change the classifier prompt.
- Do not change Analytics calculations.
- Do not expose internal model reasoning or chain-of-thought.
- Render `Nao registrado` for missing classifier model, prompt version, methodology version, LumIA version, theme, trace_id, and rationale.
- Avoid introducing new persistence or duplicating existing services.

---

## File Structure

- Modify `apps/api/app/services/learning_analytics_service.py`: add missing persisted metadata fields to `_question_evidence`.
- Modify `apps/api/test_learning_analytics_service.py`: make the current subject evidence test fail first by asserting the extra metadata contract.
- Modify `apps/web/src/lib/api.ts`: add `dok_methodology_version`, `lumia_version`, and `trace_id` to `QuestionEvidence`.
- Modify `apps/web/src/components/analytics/QuestionEvidencePanel.tsx`: render classification summary, justification, persisted evidence, and metadata.

### Task 1: Backend Evidence Contract

**Files:**
- Modify: `apps/api/test_learning_analytics_service.py`
- Modify: `apps/api/app/services/learning_analytics_service.py`

**Interfaces:**
- Consumes: persisted interaction rows returned by `learning_store.list_academic_interactions`.
- Produces: `question_evidence[]` objects containing `dok_methodology_version?: string | null`, `lumia_version?: string | null`, and `trace_id?: string | null`.

- [ ] **Step 1: Write the failing test**

Update `_seed_student` in `apps/api/test_learning_analytics_service.py` so seeded rows can override `lumia_version` and `trace_id`:

```python
            lumia_version=row.get("lumia_version", "test-version"),
            trace_id=row.get("trace_id", f"{student_id}-{index}"),
```

In `test_subject_analytics_includes_recent_question_evidence_with_model_rationale`, add metadata to the second row:

```python
                "dok_methodology_version": "webb_dok_cognitive_load_v1",
                "lumia_version": "lumia-test-version",
                "trace_id": "trace-compare",
```

Then add assertions after the existing `latest["dok_rationale"]` assertion:

```python
    assert latest["dok_methodology_version"] == "webb_dok_cognitive_load_v1"
    assert latest["lumia_version"] == "lumia-test-version"
    assert latest["trace_id"] == "trace-compare"
```

- [ ] **Step 2: Run test to verify it fails**

Run:

```bash
cd apps/api
python -m pytest test_learning_analytics_service.py::test_subject_analytics_includes_recent_question_evidence_with_model_rationale -q
```

Expected: FAIL with a missing key such as `KeyError: 'dok_methodology_version'`.

- [ ] **Step 3: Write minimal implementation**

In `LearningAnalyticsService._question_evidence`, add these keys to each evidence object:

```python
                "dok_methodology_version": row.get("dok_methodology_version"),
                "lumia_version": row.get("lumia_version"),
                "trace_id": row.get("trace_id"),
```

- [ ] **Step 4: Run test to verify it passes**

Run:

```bash
cd apps/api
python -m pytest test_learning_analytics_service.py::test_subject_analytics_includes_recent_question_evidence_with_model_rationale -q
```

Expected: PASS.

### Task 2: Frontend Traceability Rendering

**Files:**
- Modify: `apps/web/src/lib/api.ts`
- Modify: `apps/web/src/components/analytics/QuestionEvidencePanel.tsx`

**Interfaces:**
- Consumes: `QuestionEvidence` with DOK, confidence, question, theme, student, timestamp, source, classifier model, prompt version, methodology version, LumIA version, trace id, and rationale.
- Produces: expanded question evidence UI with explicit summary, justification, persisted evidence, and metadata sections.

- [ ] **Step 1: Write the frontend contract types**

Add optional metadata to `QuestionEvidence` in `apps/web/src/lib/api.ts`:

```ts
  dok_methodology_version?: string | null;
  lumia_version?: string | null;
  trace_id?: string | null;
```

- [ ] **Step 2: Update the component implementation**

In `apps/web/src/components/analytics/QuestionEvidencePanel.tsx`, add helpers:

```tsx
function fallback(value?: string | number | null): string {
  return value === null || value === undefined || value === "" ? "Nao registrado" : String(value);
}

function EvidenceField({ label, value }: { label: string; value?: string | number | null }) {
  return (
    <div className="min-w-0 rounded-md border bg-background p-3">
      <p className="text-xs font-medium uppercase tracking-normal text-muted-foreground">{label}</p>
      <p className="mt-1 break-words text-sm leading-5">{fallback(value)}</p>
    </div>
  );
}
```

Replace the expanded accordion content with sections titled `Resumo da classificacao`, `Justificativa da classificacao`, `Evidencias persistidas`, and `Metadados da classificacao`. Use `dok_rationale` only as persisted justification and do not label it as internal reasoning.

- [ ] **Step 3: Run frontend verification**

Run:

```bash
npm --prefix apps/web run build
```

Expected: build exits with code 0.

### Task 3: Focused Regression Verification

**Files:**
- Verify: `apps/api/test_learning_analytics_service.py`
- Verify: `apps/web/src/components/analytics/QuestionEvidencePanel.tsx`
- Verify: `apps/web/src/lib/api.ts`

**Interfaces:**
- Consumes: completed backend and frontend changes from Tasks 1 and 2.
- Produces: verified implementation against the approved spec.

- [ ] **Step 1: Run backend focused test**

Run:

```bash
cd apps/api
python -m pytest test_learning_analytics_service.py::test_subject_analytics_includes_recent_question_evidence_with_model_rationale -q
```

Expected: PASS.

- [ ] **Step 2: Run frontend build**

Run:

```bash
npm --prefix apps/web run build
```

Expected: build exits with code 0.

- [ ] **Step 3: Inspect final diff**

Run:

```bash
git diff -- apps/api/app/services/learning_analytics_service.py apps/api/test_learning_analytics_service.py apps/web/src/lib/api.ts apps/web/src/components/analytics/QuestionEvidencePanel.tsx docs/superpowers/plans/2026-08-03-analytics-dok-traceability-panel.md
```

Expected: diff only changes the approved evidence contract, Analytics evidence UI, and this plan.
