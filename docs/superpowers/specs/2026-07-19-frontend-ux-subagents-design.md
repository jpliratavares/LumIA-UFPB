# Frontend UX Subagents Design

## Objective

Use a dedicated block of eight subagents to audit, refactor, and test the LumIA frontend so the product becomes clearer, more efficient, and better aligned with its academic support premise.

## Project Context

LumIA-UFPB is a monorepo with a React/Vite frontend in `apps/web` and a FastAPI backend in `apps/api`. The frontend currently exposes student and staff workflows through login, dashboard, chat, SIGAA sync, admin, analytics, suggestions, and backoffice routes. The subagent block must focus on the existing frontend surface and avoid unrelated backend or infrastructure changes unless a frontend issue cannot be validated without noting an API dependency.

## Branching

All work happens on branch `feat/frontend-ux-agent-block`. Existing untracked files named `openproject_task_audit.json` and `openproject_task_audit_summary.md` are unrelated and must not be staged, edited, deleted, or committed.

## Subagent Block

The work uses eight dedicated subagents with non-overlapping primary responsibilities:

1. `frontend-ux-auditor`
   - Evaluates user flows, clarity, navigation, cognitive load, empty states, loading states, and fit with LumIA's premise of helping students and teachers work with course content and academic doubts.
   - Produces prioritized UX findings with affected routes and practical recommendations.

2. `ui-consistency-auditor`
   - Reviews visual consistency across pages, including typography, spacing, hierarchy, cards, badges, buttons, icon usage, responsive behavior, and shadcn/ui conventions.
   - Produces concrete UI consistency findings with file references.

3. `accessibility-auditor`
   - Reviews keyboard navigation, focus affordances, button names, form labeling, semantic structure, color contrast risks, and screen-reader clarity.
   - Produces accessibility findings ranked by user impact.

4. `frontend-architecture-auditor`
   - Reviews React component boundaries, duplicated page structure, route organization, state ownership, API call patterns, and opportunities for focused extraction.
   - Produces refactoring recommendations that reduce complexity without broad rewrites.

5. `frontend-refactor-agent`
   - Implements approved frontend refactors from the audit output.
   - Keeps changes scoped to frontend files and follows existing project patterns.

6. `performance-agent`
   - Looks for avoidable frontend inefficiencies such as repeated transformations during render, oversized components, unnecessary state, avoidable re-renders, and heavy UI patterns.
   - Implements small improvements that are measurable or clearly reduce complexity.

7. `functional-tester`
   - Tests primary workflows for login, dashboard navigation, chat route entry, SIGAA sync entry, analytics, suggestions, admin, and backoffice.
   - Reports broken routes, obvious runtime errors, missing states, or UI that prevents normal task completion.

8. `regression-tester`
   - Validates that final changes do not break linting, build output, route registration, responsive layout, and existing frontend behavior.
   - Runs the project verification commands and records results.

## Execution Flow

The subagents run in four phases:

1. Audit phase:
   - `frontend-ux-auditor`
   - `ui-consistency-auditor`
   - `accessibility-auditor`
   - `frontend-architecture-auditor`

2. Consolidation phase:
   - Combine audit output into a short, prioritized implementation list.
   - Prefer fixes that improve real user workflows, reduce repeated frontend code, or prevent visible defects.
   - Defer broad redesigns, backend work, and cosmetic churn.

3. Implementation phase:
   - `frontend-refactor-agent`
   - `performance-agent`

4. Test phase:
   - `functional-tester`
   - `regression-tester`

## Constraints

- Do not create a marketing page or explanatory landing page.
- Do not add a visible "agents dashboard"; the current request is for operational subagents, not product UI.
- Do not introduce new frontend dependencies unless an existing dependency cannot reasonably solve the problem.
- Use existing React, TypeScript, Vite, Tailwind, shadcn/ui, Radix, and lucide-react patterns.
- Keep UI changes restrained and work-focused; LumIA is an academic/productivity tool, not a marketing site.
- Preserve existing route names and user-facing workflows unless a change directly fixes a bug.
- Prefer small, reviewable commits after coherent work units.
- Do not stage unrelated untracked OpenProject audit files.

## Deliverables

- A committed Superpowers spec for the eight-subagent workflow.
- A committed Superpowers implementation plan for executing the workflow.
- Frontend code changes from approved audit findings.
- Verification output from lint and build commands.
- A final summary of subagent findings, implemented changes, tests run, and remaining risks.

## Acceptance Criteria

- The eight subagent roles are explicitly defined and used during the work.
- Audit findings are consolidated before refactoring starts.
- Refactoring and performance changes stay scoped to `apps/web`.
- Functional and regression testing run after implementation.
- `npm --prefix apps/web run lint` is attempted and any failures are reported or fixed.
- `npm run web:build` is attempted and any failures are reported or fixed.
- The final branch contains only intentional project changes and does not include unrelated OpenProject audit files.
