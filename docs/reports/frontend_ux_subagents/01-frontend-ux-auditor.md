# Frontend UX Auditor
## High-Impact Findings
- Affected file(s): `apps/web/src/pages/Dashboard.tsx`, `apps/web/src/pages/Analytics.tsx`, `apps/web/src/pages/Suggestions.tsx`, `apps/web/src/pages/Admin.tsx`, `apps/web/src/pages/Backoffice.tsx`, `apps/web/src/App.tsx`
  User impact: The dashboard exposes Analytics, Suggestions, Backoffice, and Admin as icon-only shortcuts to every logged-in user, while those screens later show role errors such as restricted access. Students can easily leave the core learning flow, hit dead-end permission screens, and lose confidence in what LumIA is for.
  Concrete recommendation: Gate navigation by `user_role` and server capabilities before rendering privileged links. Use a clear primary student route set (`Dashboard -> Chat`) and a separate teacher/admin area with labeled navigation, not hidden icon buttons.

- Affected file(s): `apps/web/src/pages/Login.tsx`, `apps/web/src/pages/Dashboard.tsx`, `apps/web/src/pages/Chat.tsx`, `apps/web/src/pages/SIGAASync.tsx`, `apps/web/src/pages/Analytics.tsx`, `apps/web/src/pages/Suggestions.tsx`, `apps/web/src/pages/Admin.tsx`, `apps/web/src/pages/Backoffice.tsx`
  User impact: Many visible strings render with mojibake (`UsuÃ¡rio`, `matÃ©rias`, `dÃºvidas`, `SincronizaÃ§Ã£o`). For a Portuguese academic product, broken accents make the interface look unreliable and slow comprehension across every major flow.
  Concrete recommendation: Normalize source files and build output to UTF-8, replace corrupted strings, and add a lightweight text rendering check for the main routes so Portuguese labels remain readable.

- Affected file(s): `apps/web/src/pages/Chat.tsx`
  User impact: Chat initialization and material loading failures are only logged to the console. If `/chat` creation fails, the input remains disabled because `chatId` is missing, but the page still says `IA Ativa` once initialization stops. Students have no recovery path when the core doubt-resolution flow is unavailable.
  Concrete recommendation: Add explicit chat states: initializing, ready, failed, and retrying. On failure, show a visible error near the composer with a `Tentar novamente` action, keep the status badge aligned with reality, and explain whether the issue is connection, authentication, or unavailable course content.

- Affected file(s): `apps/web/src/pages/Dashboard.tsx`, `apps/web/src/pages/SIGAASync.tsx`, `apps/web/src/App.tsx`
  User impact: `/sigaa-sync` is registered and has a complete sync screen, but the dashboard empty state only says to log in to SIGAA and provides no route to start or repair synchronization. A user with zero subjects can get stuck at an empty dashboard even though a sync route exists.
  Concrete recommendation: Connect the empty and error states to the sync workflow. Add a primary `Sincronizar SIGAA` action when no subjects are found, surface sync errors from `/api/sigaa/sync/status`, and make the dashboard state distinguish "not synced", "sync failed", and "no enrolled subjects".

## Medium-Impact Findings
- Affected file(s): `apps/web/src/pages/Dashboard.tsx`
  User impact: The `Calendario` and `Notas` tabs are visible but only show `Em breve...`. They compete with the main course-to-chat task and set expectations for unavailable features.
  Concrete recommendation: Remove unavailable tabs from primary navigation until they are functional, or mark them as disabled with a short availability note outside the main task path.

- Affected file(s): `apps/web/src/pages/Dashboard.tsx`, `apps/web/src/pages/Admin.tsx`, `apps/web/src/pages/Backoffice.tsx`
  User impact: The app mixes SIGAA branding, LumIA branding, admin operations, and student chat in similar headers. Users may not understand when they are in the institutional login shell, the LumIA assistant, or an administrative console.
  Concrete recommendation: Establish route-specific information architecture: `LumIA` as the assistant product, SIGAA as the data source, and admin/backoffice as clearly separated operational tools. Use consistent page titles and breadcrumbs across non-chat routes.

- Affected file(s): `apps/web/src/pages/Analytics.tsx`, `apps/web/src/pages/Suggestions.tsx`
  User impact: Teacher-facing analytics and interventions show raw or truncated question text in dense charts/cards, but do not guide the teacher from "what students asked" to "what should I do next" beyond the separate suggestions page. Long labels can reduce scanability and the insight hierarchy is unclear.
  Concrete recommendation: Add a teacher workflow: select subject and period, review top themes, open supporting question examples, then create or accept an intervention. Use concise theme labels in charts and move full student questions into expandable details.

- Affected file(s): `apps/web/src/pages/Suggestions.tsx`
  User impact: `Nao vou aplicar` and `Gerar nova intervencao` both send the same `recusar` decision. The user intent is different, but the UI collapses both actions into a rejection and may make teachers unsure whether they are dismissing the current idea or requesting an alternative.
  Concrete recommendation: Split the actions semantically in the API/UI contract. Use `Recusar` for final dismissal and `Pedir outra sugestao` for replacement, with loading feedback on the specific action selected.

- Affected file(s): `apps/web/src/pages/Admin.tsx`
  User impact: The Admin page combines material upload, course viewing, subject creation, and token-limit administration in one tabbed screen. This creates high cognitive load and raises the chance that a teacher trying to add content wanders into system-limit controls.
  Concrete recommendation: Separate content management from platform administration. Keep `Gerenciar Materiais` focused on selecting a subject, adding material, and seeing indexing status; move token limits to a protected admin-only route or section.

- Affected file(s): `apps/web/src/pages/SIGAASync.tsx`, `apps/web/src/pages/Admin.tsx`
  User impact: Several actions describe incomplete behavior after success, such as "O download sera implementado em breve" and local-only material mutations in admin removal/add flows. Users receive success feedback for actions that may not produce durable or useful results.
  Concrete recommendation: Do not present unfinished operations as successful. Disable incomplete actions, label them as unavailable, or wire them to real persistence before exposing them in the main workflow.

## Low-Impact Findings
- Affected file(s): `apps/web/src/pages/Dashboard.tsx`
  User impact: The notification bell has no `onClick`, label, or visible state. Users may expect notifications but receive no feedback.
  Concrete recommendation: Hide the bell until notifications exist, or add a menu/empty state that explains there are no notifications.

- Affected file(s): `apps/web/src/pages/Chat.tsx`
  User impact: The mobile layout hides the materials sidebar completely, so students on small screens cannot inspect which course files LumIA is using. This weakens trust in source-grounded answers.
  Concrete recommendation: Add a mobile materials drawer or collapsible source panel reachable from the chat header.

- Affected file(s): `apps/web/src/pages/Chat.tsx`
  User impact: The composer helper says LumIA uses `Groq e FAISS`, which is implementation detail rather than learner-centered guidance. It can distract students from asking course questions and may not help them understand answer reliability.
  Concrete recommendation: Replace with user-facing copy such as "Respostas baseadas nos materiais desta disciplina" and keep model/index details in diagnostics or admin views.

- Affected file(s): `apps/web/src/pages/Analytics.tsx`, `apps/web/src/pages/Backoffice.tsx`, `apps/web/src/pages/Suggestions.tsx`
  User impact: Loading states are plain text cards (`Carregando...`, `Carregando metricas...`) with no sense of scope or next step. Slow data fetches can feel stalled.
  Concrete recommendation: Use route-specific skeletons or progress text, such as "Carregando duvidas da turma" or "Carregando metricas de indexacao", and keep the page header visible during loading.

- Affected file(s): `apps/web/src/pages/SIGAASync.tsx`
  User impact: The sync screen asks for SIGAA credentials again even after login/session data exists. Users may wonder why they must re-enter sensitive credentials and whether the app stores them.
  Concrete recommendation: Explain why credentials are required for sync, how they are used, and whether they are stored. If possible, prefill username from session and keep password entry scoped to the sync action.

## Recommended Fixes
1. Repair Portuguese text encoding across all audited routes before other UX polish; broken labels affect every user flow.
2. Redesign navigation around roles: student routes should emphasize subject selection and chat, while teacher/admin routes should be labeled, permission-aware, and separated from the student dashboard.
3. Make the core student recovery paths explicit: no subjects should lead to SIGAA sync, failed chat initialization should lead to retry, and missing materials should explain who can add content.
4. Replace placeholder or incomplete functionality with disabled, hidden, or clearly scoped states until it is functional.
5. Simplify teacher workflows by connecting Analytics and Suggestions into one decision path: identify recurring doubts, inspect examples, accept or request an intervention, and track status.
6. Split operational admin tasks by intent: course content management, system health/backoffice, and token limits should not compete in one undifferentiated screen.
7. Improve loading, empty, and error states with route-specific language, visible retry actions, and clearer ownership of next steps.
