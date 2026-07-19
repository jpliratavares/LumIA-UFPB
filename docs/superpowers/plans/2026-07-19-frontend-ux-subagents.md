# Frontend UX Subagents Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Execute an eight-subagent frontend audit, refactor, and test workflow for LumIA-UFPB.

**Architecture:** The workflow is report-driven: audit subagents inspect the existing React/Vite frontend and write focused reports, a consolidation pass converts those findings into a short implementation backlog, implementation agents apply scoped frontend changes, and tester agents verify behavior and regression risk. Code changes stay in `apps/web`; workflow evidence is saved under `docs/reports`.

**Tech Stack:** React 18, TypeScript, Vite, Tailwind CSS, shadcn/ui, Radix UI, lucide-react, npm workspaces.

## Global Constraints

- Branch: `feat/frontend-ux-agent-block`.
- Do not stage, edit, delete, or commit `openproject_task_audit.json` or `openproject_task_audit_summary.md`.
- Do not create a visible "agents dashboard"; the request is for operational subagents, not product UI.
- Do not introduce new frontend dependencies unless an existing dependency cannot reasonably solve the problem.
- Use existing React, TypeScript, Vite, Tailwind, shadcn/ui, Radix, and lucide-react patterns.
- Keep UI changes restrained and work-focused; LumIA is an academic/productivity tool.
- Preserve existing route names and user-facing workflows unless a change directly fixes a bug.
- Refactoring and performance changes stay scoped to `apps/web`.
- Attempt `npm --prefix apps/web run lint` and `npm run web:build`; report or fix failures.

---

### Task 1: Prepare Audit Workspace

**Files:**
- Create: `docs/reports/frontend_ux_subagents/README.md`

**Interfaces:**
- Produces: report directory consumed by Tasks 2-8.
- Consumes: `docs/superpowers/specs/2026-07-19-frontend-ux-subagents-design.md`

- [ ] **Step 1: Create report directory README**

Create `docs/reports/frontend_ux_subagents/README.md` with:

```markdown
# Frontend UX Subagents Report

This directory records the eight-subagent frontend audit, refactor, and test workflow for LumIA-UFPB.

## Scope

- Frontend app: `apps/web`
- Routes: `/`, `/dashboard`, `/chat/:id`, `/sigaa-sync`, `/admin`, `/analytics`, `/suggestions`, `/backoffice`
- Branch: `feat/frontend-ux-agent-block`

## Reports

- `01-frontend-ux-auditor.md`
- `02-ui-consistency-auditor.md`
- `03-accessibility-auditor.md`
- `04-frontend-architecture-auditor.md`
- `05-consolidated-backlog.md`
- `06-frontend-refactor-agent.md`
- `07-performance-agent.md`
- `08-functional-tester.md`
- `09-regression-tester.md`
```

- [ ] **Step 2: Verify workspace is clean except known unrelated files**

Run: `git status --short`

Expected: the new README plus the two unrelated OpenProject files may appear; no other unexpected changes.

- [ ] **Step 3: Commit report workspace**

```bash
git add docs/reports/frontend_ux_subagents/README.md
git commit -m "docs: prepare frontend UX subagent reports"
```

---

### Task 2: Run Audit Subagents

**Files:**
- Create: `docs/reports/frontend_ux_subagents/01-frontend-ux-auditor.md`
- Create: `docs/reports/frontend_ux_subagents/02-ui-consistency-auditor.md`
- Create: `docs/reports/frontend_ux_subagents/03-accessibility-auditor.md`
- Create: `docs/reports/frontend_ux_subagents/04-frontend-architecture-auditor.md`

**Interfaces:**
- Consumes: current frontend files under `apps/web/src`.
- Produces: four audit reports consumed by Task 3.

- [ ] **Step 1: Dispatch `frontend-ux-auditor`**

The subagent must inspect user flows in:

```text
apps/web/src/pages/Login.tsx
apps/web/src/pages/Dashboard.tsx
apps/web/src/pages/Chat.tsx
apps/web/src/pages/SIGAASync.tsx
apps/web/src/pages/Analytics.tsx
apps/web/src/pages/Suggestions.tsx
apps/web/src/pages/Admin.tsx
apps/web/src/pages/Backoffice.tsx
```

It must write `docs/reports/frontend_ux_subagents/01-frontend-ux-auditor.md` with sections:

```markdown
# Frontend UX Auditor

## High-Impact Findings

## Medium-Impact Findings

## Low-Impact Findings

## Recommended Fixes
```

- [ ] **Step 2: Dispatch `ui-consistency-auditor`**

The subagent must inspect visual consistency across pages and shared UI components in:

```text
apps/web/src/pages
apps/web/src/components
apps/web/src/index.css
```

It must write `docs/reports/frontend_ux_subagents/02-ui-consistency-auditor.md` with sections:

```markdown
# UI Consistency Auditor

## High-Impact Findings

## Medium-Impact Findings

## Low-Impact Findings

## Recommended Fixes
```

- [ ] **Step 3: Dispatch `accessibility-auditor`**

The subagent must inspect keyboard access, labels, semantic controls, accessible names, loading/error states, and contrast risks in:

```text
apps/web/src/pages
apps/web/src/components
```

It must write `docs/reports/frontend_ux_subagents/03-accessibility-auditor.md` with sections:

```markdown
# Accessibility Auditor

## High-Impact Findings

## Medium-Impact Findings

## Low-Impact Findings

## Recommended Fixes
```

- [ ] **Step 4: Dispatch `frontend-architecture-auditor`**

The subagent must inspect React component boundaries, duplicated data access helpers, route-level duplication, component size, state ownership, and API call consistency.

It must write `docs/reports/frontend_ux_subagents/04-frontend-architecture-auditor.md` with sections:

```markdown
# Frontend Architecture Auditor

## High-Impact Findings

## Medium-Impact Findings

## Low-Impact Findings

## Recommended Fixes
```

- [ ] **Step 5: Commit audit reports**

```bash
git add docs/reports/frontend_ux_subagents/01-frontend-ux-auditor.md docs/reports/frontend_ux_subagents/02-ui-consistency-auditor.md docs/reports/frontend_ux_subagents/03-accessibility-auditor.md docs/reports/frontend_ux_subagents/04-frontend-architecture-auditor.md
git commit -m "docs: add frontend UX subagent audits"
```

---

### Task 3: Consolidate Audit Backlog

**Files:**
- Create: `docs/reports/frontend_ux_subagents/05-consolidated-backlog.md`

**Interfaces:**
- Consumes: audit reports from Task 2.
- Produces: prioritized implementation backlog consumed by Tasks 4 and 5.

- [ ] **Step 1: Read all audit reports**

Read:

```text
docs/reports/frontend_ux_subagents/01-frontend-ux-auditor.md
docs/reports/frontend_ux_subagents/02-ui-consistency-auditor.md
docs/reports/frontend_ux_subagents/03-accessibility-auditor.md
docs/reports/frontend_ux_subagents/04-frontend-architecture-auditor.md
```

- [ ] **Step 2: Write consolidated backlog**

Create `docs/reports/frontend_ux_subagents/05-consolidated-backlog.md` with:

```markdown
# Consolidated Frontend Backlog

## Implement Now

Each item in this section must name exact files and the reason it improves UX, frontend maintainability, accessibility, or performance.

## Defer

Each item in this section must explain why it is out of scope for this branch.

## Do Not Implement

Each item in this section must explain why the finding is rejected or already handled.
```

- [ ] **Step 3: Commit consolidated backlog**

```bash
git add docs/reports/frontend_ux_subagents/05-consolidated-backlog.md
git commit -m "docs: consolidate frontend UX audit backlog"
```

---

### Task 4: Run Frontend Refactor Agent

**Files:**
- Modify: selected files under `apps/web/src`
- Create: `docs/reports/frontend_ux_subagents/06-frontend-refactor-agent.md`

**Interfaces:**
- Consumes: `docs/reports/frontend_ux_subagents/05-consolidated-backlog.md`
- Produces: scoped frontend refactors and refactor report.

- [ ] **Step 1: Dispatch `frontend-refactor-agent`**

The subagent must implement only backlog items from `## Implement Now` that reduce duplication, improve component boundaries, or make user flows clearer. It must not add routes, dependencies, or product UI for agents.

- [ ] **Step 2: Write refactor report**

The subagent must write `docs/reports/frontend_ux_subagents/06-frontend-refactor-agent.md` with:

```markdown
# Frontend Refactor Agent

## Changes Implemented

## Files Modified

## Backlog Items Deferred

## Verification
```

- [ ] **Step 3: Run frontend lint after refactor**

Run: `npm --prefix apps/web run lint`

Expected: PASS, or documented failures in the refactor report with exact error messages.

- [ ] **Step 4: Commit refactor changes**

```bash
git add apps/web/src docs/reports/frontend_ux_subagents/06-frontend-refactor-agent.md
git commit -m "refactor: improve frontend UX maintainability"
```

---

### Task 5: Run Performance Agent

**Files:**
- Modify: selected files under `apps/web/src`
- Create: `docs/reports/frontend_ux_subagents/07-performance-agent.md`

**Interfaces:**
- Consumes: `docs/reports/frontend_ux_subagents/05-consolidated-backlog.md`
- Produces: scoped performance improvements and performance report.

- [ ] **Step 1: Dispatch `performance-agent`**

The subagent must implement only small, low-risk performance improvements from `## Implement Now`, such as memoizing expensive derived lists, extracting repeated calculations, removing unused imports, or avoiding repeated session storage/header logic where existing helpers already support it.

- [ ] **Step 2: Write performance report**

The subagent must write `docs/reports/frontend_ux_subagents/07-performance-agent.md` with:

```markdown
# Performance Agent

## Changes Implemented

## Files Modified

## Avoided Changes

## Verification
```

- [ ] **Step 3: Run frontend lint after performance changes**

Run: `npm --prefix apps/web run lint`

Expected: PASS, or documented failures in the performance report with exact error messages.

- [ ] **Step 4: Commit performance changes**

```bash
git add apps/web/src docs/reports/frontend_ux_subagents/07-performance-agent.md
git commit -m "perf: tighten frontend rendering and helpers"
```

---

### Task 6: Run Functional Tester

**Files:**
- Create: `docs/reports/frontend_ux_subagents/08-functional-tester.md`

**Interfaces:**
- Consumes: final frontend after Tasks 4 and 5.
- Produces: functional test report consumed by Task 7.

- [ ] **Step 1: Dispatch `functional-tester`**

The subagent must inspect and, where possible, exercise these workflows:

```text
/ login form rendering and submit states
/dashboard dashboard navigation and empty/loading states
/chat/:id chat entry, disabled send state, message input behavior
/sigaa-sync credentials form and sync status states
/admin admin material/token management surfaces
/analytics analytics loading/error/empty/data paths
/suggestions intervention queue filtering and decision controls
/backoffice system metrics loading/error/empty/data paths
```

- [ ] **Step 2: Write functional test report**

The subagent must write `docs/reports/frontend_ux_subagents/08-functional-tester.md` with:

```markdown
# Functional Tester

## Tested Workflows

## Findings

## Fixes Required Before Completion

## Residual Risks
```

- [ ] **Step 3: Fix blocking functional issues**

If the report lists blocking issues under `## Fixes Required Before Completion`, fix them in `apps/web/src`, re-run relevant checks, and update the report with the result.

- [ ] **Step 4: Commit functional test report and fixes**

```bash
git add apps/web/src docs/reports/frontend_ux_subagents/08-functional-tester.md
git commit -m "test: record frontend functional validation"
```

---

### Task 7: Run Regression Tester

**Files:**
- Create: `docs/reports/frontend_ux_subagents/09-regression-tester.md`

**Interfaces:**
- Consumes: final frontend after functional fixes.
- Produces: regression verification report.

- [ ] **Step 1: Dispatch `regression-tester`**

The subagent must run:

```bash
npm --prefix apps/web run lint
npm run web:build
```

It must inspect route registration in `apps/web/src/App.tsx` and confirm that route names are preserved.

- [ ] **Step 2: Write regression report**

The subagent must write `docs/reports/frontend_ux_subagents/09-regression-tester.md` with:

```markdown
# Regression Tester

## Commands Run

## Route Registration Check

## Build and Lint Result

## Remaining Risks
```

- [ ] **Step 3: Fix blocking regression issues**

If lint or build fails because of branch changes, fix the issue in `apps/web/src`, re-run the failing command, and update the regression report.

- [ ] **Step 4: Commit regression report and fixes**

```bash
git add apps/web/src docs/reports/frontend_ux_subagents/09-regression-tester.md
git commit -m "test: verify frontend regression checks"
```

---

### Task 8: Final Branch Review

**Files:**
- No required file changes unless review finds a blocking issue.

**Interfaces:**
- Consumes: all reports and code changes.
- Produces: final readiness assessment.

- [ ] **Step 1: Check final status**

Run: `git status --short --branch`

Expected: branch is `feat/frontend-ux-agent-block`; unrelated OpenProject files remain unstaged if still present.

- [ ] **Step 2: Review branch diff**

Run: `git diff --stat HEAD~7..HEAD`

Expected: changed files are limited to `docs/superpowers`, `docs/reports/frontend_ux_subagents`, and scoped `apps/web` files.

- [ ] **Step 3: Run final verification**

Run:

```bash
npm --prefix apps/web run lint
npm run web:build
```

Expected: PASS, or final answer must report exact failures and whether they pre-existed or were introduced by this branch.
