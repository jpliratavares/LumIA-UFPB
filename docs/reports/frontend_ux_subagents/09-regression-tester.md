# Regression Tester

## Commands Run

- `npm --prefix apps/web run lint`
  - Exit code: 0
  - Output:
    - `> vite_react_shadcn_ts@0.0.0 lint`
    - `> eslint .`
- `npm run web:build`
  - Exit code: 0
  - Output:
    - `> web:build`
    - `> npm --prefix apps/web run build`
    - `> vite_react_shadcn_ts@0.0.0 build`
    - `> vite build`
    - `vite v8.0.14 building client environment for production...`
    - `3122 modules transformed.`
    - `dist/index.html 1.44 kB | gzip: 0.59 kB`
    - `dist/assets/index-DxPADi2M.css 64.61 kB | gzip: 11.48 kB`
    - `dist/assets/index-C4aUROh2.js 888.67 kB | gzip: 251.04 kB`
    - `built in 3.79s`

## Route Registration Check

Inspected `apps/web/src/App.tsx`. Required route names are preserved:

- `/`
- `/dashboard`
- `/chat/:id`
- `/sigaa-sync`
- `/admin`
- `/analytics`
- `/suggestions`
- `/backoffice`
- `*`

## Build and Lint Result

PASS. Lint and production build both exited with code 0.

Build emitted non-blocking warnings:

- Browserslist/caniuse-lite data is 13 months old.
- Vite reported significant plugin timing breakdown.
- One generated JavaScript chunk is larger than 500 kB after minification.

## Remaining Risks

- No blocking regression found in the required checks.
- Current `git status --short --branch` before writing this report showed only the branch line and unrelated untracked audit files:
  - `## feat/frontend-ux-agent-block`
  - `?? openproject_task_audit.json`
  - `?? openproject_task_audit_summary.md`
- This report file was created as the only task-owned workspace change.
