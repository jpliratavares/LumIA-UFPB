# Frontend Refactor Agent

## Changes Implemented

- Repaired visible Portuguese mojibake in the allowed frontend files; a Unicode code-point scan no longer finds common mojibake markers.
- Converted Dashboard subject cards from clickable non-semantic cards to router links with focus styling and accessible names.
- Added explicit accessible names to icon-only buttons in Dashboard, Chat, and Admin.
- Added a direct `Sincronizar SIGAA` action to the Dashboard empty-subject state.
- Replaced Chat composer implementation copy about Groq/FAISS with learner-facing material-grounding copy.
- Removed leftover Vite starter styles from `App.css`.
- Added `toSubjectApiKey` in `format.ts` and used it in Chat and Admin subject API paths.

## Files Modified

- `apps/web/src/App.css`
- `apps/web/src/lib/format.ts`
- `apps/web/src/pages/Admin.tsx`
- `apps/web/src/pages/Chat.tsx`
- `apps/web/src/pages/Dashboard.tsx`

## Backlog Items Deferred

- Agents dashboard: not implemented per explicit scope.
- New dependencies: not added.
- Broad route guards, React Query migration, Admin decomposition, shared shell extraction, analytics chart summaries, Suggestions API contract changes, and mobile chat materials drawer remain deferred because they are broader than the safe branch scope.

## Verification

- Passed: `npm --prefix apps/web run lint`.
- Passed: Node-based scan for mojibake marker code points across the allowed frontend files.
