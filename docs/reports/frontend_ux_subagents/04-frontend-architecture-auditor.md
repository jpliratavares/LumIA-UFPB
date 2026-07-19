# Frontend Architecture Auditor

## High-Impact Findings

1. Route pages bypass the existing React Query boundary.
   - Affected file(s): `apps/web/src/App.tsx`, `apps/web/src/pages/Analytics.tsx`, `apps/web/src/pages/Backoffice.tsx`, `apps/web/src/pages/Dashboard.tsx`, `apps/web/src/pages/Chat.tsx`, `apps/web/src/pages/Admin.tsx`, `apps/web/src/pages/SIGAASync.tsx`, `apps/web/src/pages/Suggestions.tsx`
   - Maintainability impact: `App.tsx` creates a `QueryClientProvider`, but every inspected page still owns raw `fetch`, loading, error, retry, cache, and stale-data behavior locally. This makes server-state behavior inconsistent across routes and increases the chance that bug fixes in one page will not be copied to the others.
   - Concrete recommendation: Introduce a small `apps/web/src/lib/api-client.ts` wrapper plus route-focused hooks such as `useSubjects`, `useSigaaSyncStatus`, `useAdminSubjects`, `useAnalytics`, `useInnovationSuggestions`, and `useBackofficeStats`. Back these hooks with React Query for request lifecycle, caching, invalidation after mutations, and shared error handling.

2. Authentication and request headers are duplicated and inconsistent.
   - Affected file(s): `apps/web/src/lib/api.ts`, `apps/web/src/pages/Admin.tsx`, `apps/web/src/pages/SIGAASync.tsx`, `apps/web/src/pages/Dashboard.tsx`, `apps/web/src/pages/Chat.tsx`, `apps/web/src/pages/Login.tsx`
   - Maintainability impact: `getAuthHeaders()` sets both `Authorization` and `X-User-Id` when both values exist, while `SIGAASync.tsx` and `Admin.tsx` hand-roll branches that send one or the other. `Login.tsx`, `Dashboard.tsx`, `Chat.tsx`, and `Admin.tsx` also read/write `sessionStorage` directly. Any auth contract change would require coordinated edits across many pages.
   - Concrete recommendation: Centralize auth in a `useAuthSession` hook and a single request helper that handles JSON, `FormData`, token-vs-user-id precedence, response parsing, and 401/403 handling. Keep Basic auth for token-limit administration as an explicit alternate helper so it is not mixed with normal user auth paths.

3. `Admin.tsx` is a feature cluster rather than a page boundary.
   - Affected file(s): `apps/web/src/pages/Admin.tsx`
   - Maintainability impact: The component is 1105 lines and owns course merging, token-limit administration, subject creation, file selection validation, file upload, URL upload, removal, messages, and three large tab UIs. The state group at the top mixes unrelated concerns, so changing one tab can affect loading and message behavior in another tab.
   - Concrete recommendation: Split into container plus feature modules: `AdminMaterialsTab`, `AdminCoursesTab`, `AdminTokenLimitsTab`, `NewSubjectForm`, `MaterialUploadForm`, `MaterialList`, and hooks such as `useAdminCourses`, `useMaterialUploads`, and `useTokenLimits`. Keep only route-level navigation and tab composition in `Admin.tsx`.

4. Route access control is page-local and incomplete.
   - Affected file(s): `apps/web/src/App.tsx`, `apps/web/src/pages/Dashboard.tsx`, `apps/web/src/pages/Admin.tsx`, `apps/web/src/pages/Analytics.tsx`, `apps/web/src/pages/Suggestions.tsx`, `apps/web/src/pages/Backoffice.tsx`, `apps/web/src/pages/SIGAASync.tsx`, `apps/web/src/pages/Chat.tsx`
   - Maintainability impact: `App.tsx` exposes all private routes directly. `Dashboard.tsx` performs a local session check and redirect, while admin/teacher-oriented pages rely on failed API calls to reveal authorization state. This spreads route policy across UI and backend responses, making frontend route behavior harder to reason about.
   - Concrete recommendation: Add route wrappers such as `RequireAuth` and `RequireRole` around protected routes in `App.tsx`. Let pages assume valid route context and reserve API 403 handling for expired sessions or backend-level permission failures.

## Medium-Impact Findings

1. Page headers and back-navigation patterns are repeated.
   - Affected file(s): `apps/web/src/pages/Login.tsx`, `apps/web/src/pages/Dashboard.tsx`, `apps/web/src/pages/Chat.tsx`, `apps/web/src/pages/Admin.tsx`, `apps/web/src/pages/Analytics.tsx`, `apps/web/src/pages/Suggestions.tsx`, `apps/web/src/pages/Backoffice.tsx`
   - Maintainability impact: Header markup, icons, sticky primary bars, dashboard/back buttons, and brand labels are manually rebuilt per route. Small navigation or branding changes will require multi-file edits and can drift visually or behaviorally.
   - Concrete recommendation: Extract `AppHeader`, `PageHeader`, and `BackToDashboardButton` components. Use props for title, subtitle, leading action, trailing actions, and role-specific navigation.

2. Analytics and suggestions duplicate the same admin-data page lifecycle.
   - Affected file(s): `apps/web/src/pages/Analytics.tsx`, `apps/web/src/pages/Suggestions.tsx`, `apps/web/src/pages/Backoffice.tsx`
   - Maintainability impact: These pages repeat period options, loading cards, 403 copy, generic error construction, and subject filtering/display conventions. This makes admin reporting pages harder to extend consistently.
   - Concrete recommendation: Extract shared constants and components: `PERIOD_OPTIONS`, `PeriodSelect`, `AdminPageState`, `SubjectSelect`, and a `useAdminQuery` helper or React Query wrapper that normalizes loading/error/empty states.

3. API response types are local to pages and duplicated by shape.
   - Affected file(s): `apps/web/src/pages/Admin.tsx`, `apps/web/src/pages/Chat.tsx`, `apps/web/src/pages/SIGAASync.tsx`, `apps/web/src/pages/Analytics.tsx`, `apps/web/src/pages/Suggestions.tsx`, `apps/web/src/pages/Backoffice.tsx`
   - Maintainability impact: Shared concepts like course, subject, material/file, sync status, and analytics payloads are redefined per page. For example, `Admin.tsx`, `Chat.tsx`, and `SIGAASync.tsx` each define material/file shapes with different optional field names. Backend response changes will be discovered only by runtime failures or scattered TypeScript edits.
   - Concrete recommendation: Move frontend API contracts into `apps/web/src/lib/types.ts` or endpoint-specific files under `apps/web/src/lib/api/`. Add normalizers such as `normalizeMaterial`, `normalizeSubjectId`, and `normalizeCourseFiles` so UI components consume stable frontend types.

4. Subject and file display normalization is not consistently applied.
   - Affected file(s): `apps/web/src/lib/format.ts`, `apps/web/src/pages/Dashboard.tsx`, `apps/web/src/pages/Chat.tsx`, `apps/web/src/pages/Admin.tsx`, `apps/web/src/pages/Analytics.tsx`, `apps/web/src/pages/Suggestions.tsx`, `apps/web/src/pages/Backoffice.tsx`, `apps/web/src/pages/SIGAASync.tsx`
   - Maintainability impact: `Dashboard`, `Chat`, and `Admin` use `formatSubjectName`, while `Analytics`, `Suggestions`, `Backoffice`, and `SIGAASync` often use raw `replace(/_/g, " ")` or unformatted backend strings. This creates route-level display drift and encourages new formatting logic in page JSX.
   - Concrete recommendation: Standardize on `formatSubjectName` and `formatFileName` for all route displays. Add a separate `toSubjectApiKey` helper for API paths instead of repeating `subject.replace(/\s+/g, "_")` in `Admin.tsx` and `Chat.tsx`.

5. Chat owns multiple components and side effects inside one route file.
   - Affected file(s): `apps/web/src/pages/Chat.tsx`, `apps/web/src/components/MessageContent.tsx`
   - Maintainability impact: `Chat.tsx` owns material loading, chat initialization, message submission, scroll behavior, header rendering, material sidebar, message bubbles, source badges, typing indicator, and composer state in one component. The message id generation also depends on the current `messages.length` captured before async work completes, which is fragile if sends are later parallelized or retried.
   - Concrete recommendation: Extract `useChatSession`, `useSubjectMaterials`, `ChatHeader`, `MaterialsSidebar`, `MessageList`, `MessageBubble`, `TypingIndicator`, and `ChatComposer`. Generate client message ids with a monotonic ref or UUID helper rather than deriving ids from array length.

## Low-Impact Findings

1. Shared UI components are available but not always used.
   - Affected file(s): `apps/web/src/pages/Admin.tsx`, `apps/web/src/components/ui/select.tsx`, `apps/web/src/components/ui/input.tsx`
   - Maintainability impact: `Admin.tsx` uses native `<select>` with hand-written classes while nearby pages use the shared `Select` component. This increases styling and accessibility variance in the same app shell.
   - Concrete recommendation: Replace native admin selects with the existing shared `Select` primitives when the admin page is decomposed.

2. `MessageContent` is a hand-rolled markdown subset.
   - Affected file(s): `apps/web/src/components/MessageContent.tsx`, `apps/web/src/pages/Chat.tsx`
   - Maintainability impact: The component parses only bold, inline code, and simple lists. As model answers become more varied, this parser will accumulate edge cases and route-specific rendering fixes.
   - Concrete recommendation: Either document the intentionally small markdown subset and keep it isolated, or replace it with a vetted markdown renderer configured with the allowed elements for chat answers.

3. Unused compatibility and utility surface should be reviewed.
   - Affected file(s): `apps/web/src/components/NavLink.tsx`, `apps/web/src/lib/api.ts`, `apps/web/src/App.tsx`
   - Maintainability impact: `NavLink.tsx` is present but not used in inspected routes, `isAuthenticated()` is defined but route guarding does not use it, and React Query is configured without query hooks. Unused shared surfaces make it harder to tell which architectural direction is canonical.
   - Concrete recommendation: During the route/auth refactor, either wire these utilities into the app architecture or remove them if they are leftovers.

## Recommended Fixes

1. Create a frontend API layer first: central request helper, typed endpoint functions, shared response types, and normalizers for subjects/materials/courses.

2. Move server state to React Query hooks route by route, starting with read-heavy admin/reporting pages because they already share loading/error/period patterns.

3. Add `RequireAuth` and role-aware route wrappers in `App.tsx`, then remove duplicated session checks from individual page components.

4. Decompose `Admin.tsx` before adding new admin features. Treat each tab as a feature boundary with its own hook and presentational components.

5. Extract shared route chrome: app header, page header, back-to-dashboard action, loading/error/empty state cards, period selector, and subject selector.

6. Standardize subject/file naming helpers across every page, including analytics, suggestions, backoffice, and SIGAA sync displays.

7. Keep page files as orchestration shells: route params, navigation, hook calls, and composition only. Move business transforms and repeated JSX into `lib`, `hooks`, and focused components.
