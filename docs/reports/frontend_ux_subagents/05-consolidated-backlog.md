# Consolidated Frontend Backlog

## Implement Now

1. Repair visible Portuguese mojibake in frontend source files.
   - Files: `apps/web/src/pages/Login.tsx`, `apps/web/src/pages/Dashboard.tsx`, `apps/web/src/pages/Chat.tsx`, `apps/web/src/pages/SIGAASync.tsx`, `apps/web/src/pages/Analytics.tsx`, `apps/web/src/pages/Suggestions.tsx`, `apps/web/src/pages/Admin.tsx`, `apps/web/src/pages/Backoffice.tsx`, `apps/web/src/lib/api.ts`, `apps/web/src/lib/format.ts`.
   - Reason: broken accents affect every primary route and make the academic Portuguese interface look unreliable.

2. Make dashboard subject cards keyboard- and screen-reader-accessible.
   - Files: `apps/web/src/pages/Dashboard.tsx`.
   - Reason: the main student path from subject selection to chat currently depends on a clickable non-semantic card.

3. Add accessible names to icon-only actions.
   - Files: `apps/web/src/pages/Dashboard.tsx`, `apps/web/src/pages/Chat.tsx`, `apps/web/src/pages/Admin.tsx`.
   - Reason: screen-reader users need explicit action names for navigation, logout, send, save, cancel, delete, and admin shortcuts.

4. Connect the dashboard empty-subject state to SIGAA sync.
   - Files: `apps/web/src/pages/Dashboard.tsx`.
   - Reason: when no subjects are available, the app already has a sync route but the user has no direct recovery action.

5. Replace implementation-focused chat composer copy with learner-facing copy.
   - Files: `apps/web/src/pages/Chat.tsx`.
   - Reason: "Groq e FAISS" is internal detail; students need to know answers are based on course materials.

6. Remove or neutralize leftover Vite starter styles.
   - Files: `apps/web/src/App.css`.
   - Reason: starter styles can conflict with full-screen app layout if imported later and are misleading design debt.

7. Add small subject API key helper and use it where repeated inline conversion exists.
   - Files: `apps/web/src/lib/format.ts`, `apps/web/src/pages/Chat.tsx`, `apps/web/src/pages/Admin.tsx`.
   - Reason: repeated `replace(/\s+/g, "_")` logic creates display/API drift and is a low-risk maintainability improvement.

## Defer

1. Full role-aware navigation and route guards.
   - Reason: this touches auth policy across `App.tsx`, dashboard navigation, and backend permission expectations. It needs a separate route/access-control spec.

2. React Query migration and typed API client.
   - Reason: the app already has a `QueryClientProvider`, but moving all server state into hooks is a cross-route architecture migration larger than this branch.

3. Decomposing `Admin.tsx`.
   - Reason: the page is large and should be split, but doing so safely requires tests or a dedicated admin refactor plan.

4. Shared authenticated shell/header components.
   - Reason: useful consistency work, but it would touch most pages and risks visual churn without design review.

5. Accessible chart summaries and semantic tables for analytics.
   - Reason: important accessibility work, but it requires careful chart data presentation and should be done with analytics-specific acceptance criteria.

6. Splitting Suggestions actions into separate API semantics for reject vs request another suggestion.
   - Reason: the UI and API currently map both to `recusar`; changing this needs backend contract work.

7. Mobile materials drawer in chat.
   - Reason: useful UX improvement, but it introduces a new responsive interaction and should be designed/tested separately.

## Do Not Implement

1. A visible agents dashboard.
   - Reason: the user clarified that the request is for operational subagents dedicated to the assigned work, not a new product UI.

2. New frontend dependencies.
   - Reason: the selected fixes can be handled with existing React, Tailwind, shadcn/ui, Radix, and lucide-react tooling.

3. Backend or API contract changes.
   - Reason: this branch is scoped to frontend audit/refactor/test work.
