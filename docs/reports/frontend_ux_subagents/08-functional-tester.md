# Functional Tester

## Tested Workflows

- `/` login form rendering and submit states: inspected `Login.tsx` form structure, required username/password inputs, POST to `/sigaa/login`, loading button copy/disabled state, session storage writes, dashboard navigation, API error alert, and network error alert.
- `/dashboard` dashboard navigation and subject flow: inspected authentication redirect, stored user/role hydration, sync polling, `/subjects` loading, session-storage fallback, empty-subject CTA to `/sigaa-sync`, icon navigation to analytics/suggestions/backoffice/admin, logout clearing auth, and subject cards linking to `/chat/${encodeURIComponent(subject)}` with accessible names.
- `/chat/:id` chat entry and composer: inspected route subject decoding/formatting, material loading from `/subjects/:subject/files`, initial chat creation through `/chat`, disabled send state while empty/typing/uninitialized, Enter-to-send handling, input clearing, API answer/error message rendering, source badges, and back action to `/dashboard`.
- `/sigaa-sync` credentials and sync states: inspected initial status/course fetches, username/password inputs, missing-credential toast, start-sync POST to `/api/sigaa/sync/start`, already-running/started/error toasts, running progress, error status display, empty courses state, course list, refresh, and download action.
- `/admin` management surfaces: inspected course aggregation from SIGAA and filesystem subjects, material upload by file and URL, local subject creation UI, selected-course material loading/empty/list states, material removal control, token-limit admin credential gate, token-limit load/edit/save/cancel/reset states, and backoffice/dashboard navigation.
- `/analytics` analytics states: inspected period fetch from `/admin/analytics`, loading card, 403/general error messages, empty dataset copy, subject and period selectors, summary cards, bar/pie/weekly/daily chart conditional rendering, detailed question list, and navigation to dashboard/suggestions.
- `/suggestions` intervention queue: inspected period/subject/status/priority/search filters, derived subject queue modes, empty filtered state with clear-filters action, loading/error states, accept/reject/generate-new decision POST to `/admin/analytics/innovation/decision`, per-decision disabled state, accepted state controls, exhausted queue state, and resource rendering.
- `/backoffice` system metrics states: inspected fetch from `/admin/backoffice`, loading card, 403/general error messages, data cards, document subject summaries, empty document/user states, ChromaDB collection conditional rendering, and back action.

Commands run:

- `rg --files apps/web`
- `git status --short`
- `rg -n "<mojibake-marker-scan>|Utilit|Mat|Educa|C.lculo|Sincron" apps/web/src docs/reports/frontend_ux_subagents`
- `rg -n "isLoading|error|courses.length|TabsTrigger|handle(FileUpload|UrlUpload|CreateSubject|RemoveMaterial|SetLimit|ResetUsage)|aria-label|disabled=|fetch\\(" apps/web/src/pages/Admin.tsx`
- `rg -n "isLoading|error|data.subjects.length|barData|pieData|lineData|weeklyData|fetch\\(|Select|navigate" apps/web/src/pages/Analytics.tsx`
- `rg -n "isLoading|error|filteredSubjectStates|handleDecision|decisionFilter|priorityFilter|searchTerm|clearFilters|disabled=|fetch\\(" apps/web/src/pages/Suggestions.tsx`
- `rg -n "isLoading|error|data \\?|hasDocumentSubjectEntries|sharedSubjectEntries|userSubjectEntries|fetch\\(|navigate" apps/web/src/pages/Backoffice.tsx`
- `rg -n "handleLogin|loading|error|disabled=|sessionStorage|navigate|fetch\\(" apps/web/src/pages/Login.tsx apps/web/src/pages/Dashboard.tsx apps/web/src/pages/Chat.tsx apps/web/src/pages/SIGAASync.tsx`
- `npm --prefix apps/web run lint`
- `npm --prefix apps/web run build`

## Findings

- No blocking functional issue was found in the inspected frontend source.
- The final source exposes the expected primary branches for all requested routes: loading, empty, error, disabled action, success transition, and navigation behavior are present where applicable.
- The refactor changes called out in the prior reports are visible in source: dashboard subject cards are semantic links, icon-only actions on the touched routes have accessible labels, dashboard empty state links to SIGAA sync, chat composer copy is learner-facing, and subject API key conversion is centralized through `toSubjectApiKey`.
- `npm --prefix apps/web run lint` passed with exit code 0.
- `npm --prefix apps/web run build` passed with exit code 0.
- The production build emitted non-blocking warnings: stale Browserslist data, plugin timing diagnostics, and a large minified chunk warning for `dist/assets/index-*.js`.

## Fixes Required Before Completion

No blocking fixes are required before completion.

## Residual Risks

- This pass was source-level plus lint/build verification; I did not run an end-to-end browser session against mocked or live backend responses.
- Several workflows depend on backend contracts and authorization behavior that were not exercised live, including SIGAA sync, admin upload, analytics, suggestions decisions, and backoffice metrics.
- The Vite build still produces a large single application chunk. This is not a functional blocker, but route-level code splitting remains a performance follow-up.
- Some admin material and subject operations are local-state-only in the current source comments, so persistence depends on later backend/API work outside this inspection scope.
