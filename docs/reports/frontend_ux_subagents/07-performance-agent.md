# Performance Agent

## Changes Implemented

- Memoized Dashboard subject card display data so subject names are formatted once per subject list change instead of twice per card render.
- Memoized Chat subject decoding, display formatting, and API key conversion for the active route subject.
- Memoized Admin selected course lookup and removed unused session user reads from local-only material/subject handlers.
- Memoized Analytics selected subject and chart datasets so chart derivations are recalculated only when the selected analytics data changes.
- Collapsed Suggestions status counting into one pass and memoized subject select options.
- Memoized Backoffice document subject entries to avoid repeated `Object.entries` calls while rendering the document summary.

## Files Modified

- `apps/web/src/pages/Dashboard.tsx`
- `apps/web/src/pages/Chat.tsx`
- `apps/web/src/pages/Admin.tsx`
- `apps/web/src/pages/Analytics.tsx`
- `apps/web/src/pages/Suggestions.tsx`
- `apps/web/src/pages/Backoffice.tsx`
- `docs/reports/frontend_ux_subagents/07-performance-agent.md`

## Avoided Changes

- Did not start a React Query migration or typed API-client rewrite.
- Did not add route guards, shared shell extraction, Admin decomposition, chart table work, backend/API contract changes, or dependencies.
- Did not edit `openproject_task_audit.*`.

## Verification

- Passed: `npm --prefix apps/web run lint`.
