# UI Consistency Auditor

## High-Impact Findings

1. **Application shell is inconsistent across core authenticated pages.**  
   Affected files: `apps/web/src/pages/Dashboard.tsx`, `apps/web/src/pages/Admin.tsx`, `apps/web/src/pages/Chat.tsx`, `apps/web/src/pages/Analytics.tsx`, `apps/web/src/pages/Backoffice.tsx`, `apps/web/src/pages/Suggestions.tsx`, `apps/web/src/pages/SIGAASync.tsx`.  
   Consistency impact: Dashboard, Admin, and Chat use a sticky `bg-primary` header with UFPB/SIGAA branding, while Analytics, Backoffice, Suggestions, and SIGAASync use standalone `p-6` pages with local back buttons and no common shell. This makes academic/admin workflows feel like different products instead of one productivity tool.  
   Concrete recommendation: create or standardize on a shared page shell/header component for authenticated pages, with consistent container width, header height, back/navigation placement, page title treatment, and role/status affordances. Use it for Analytics, Backoffice, Suggestions, and SIGAASync instead of local page scaffolds.

2. **Form controls bypass shadcn/ui primitives in Admin while peer pages use them.**  
   Affected files: `apps/web/src/pages/Admin.tsx`, `apps/web/src/pages/Analytics.tsx`, `apps/web/src/pages/Suggestions.tsx`, `apps/web/src/components/ui/select.tsx`, `apps/web/src/components/ui/input.tsx`, `apps/web/src/components/ui/label.tsx`.  
   Consistency impact: Admin uses native `<select>`, `<input type="file">`, and lowercase `<label>` patterns around lines 667, 670, 688, 691, 731, and 734, while Analytics and Suggestions use the shadcn `Select` pattern and Login/SIGAASync use `Label`. Native controls will render differently across browsers and miss the same focus, disabled, icon, menu, and density behavior as the rest of the app.  
   Concrete recommendation: migrate Admin selects to `Select`, labels to `Label`, and wrap file upload in a small design-system file picker pattern using `Input` styling and `Button` affordances. Keep any native file input visually hidden only if the replacement preserves keyboard and screen-reader access.

3. **Global Vite starter CSS conflicts with the app-level layout system.**  
   Affected files: `apps/web/src/App.css`, `apps/web/src/index.css`, page files using `container mx-auto`.  
   Consistency impact: `App.css` still defines `#root` with `max-width: 1280px`, `padding: 2rem`, and `text-align: center`, plus leftover `.logo`, `.card`, and docs styles. If imported, it fights the full-screen shells and page containers in Dashboard, Chat, Login, and admin views; if not imported, it remains misleading design debt.  
   Concrete recommendation: remove unused starter styles or reduce `App.css` to intentional app-level rules only. Keep global typography, theme tokens, and base element styles in `index.css`, and let page shells own layout.

## Medium-Impact Findings

1. **Typography hierarchy varies by page type without an explicit scale.**  
   Affected files: `apps/web/src/pages/Login.tsx`, `apps/web/src/pages/Dashboard.tsx`, `apps/web/src/pages/Chat.tsx`, `apps/web/src/pages/Analytics.tsx`, `apps/web/src/pages/Backoffice.tsx`, `apps/web/src/pages/Suggestions.tsx`, `apps/web/src/pages/SIGAASync.tsx`, `apps/web/src/index.css`, `apps/web/src/components/ui/card.tsx`.  
   Consistency impact: `index.css` applies `font-display` to all headings, and `CardTitle` defaults to `text-2xl`, but many pages override titles to `text-sm`, `text-base`, `text-lg`, `text-2xl`, or `text-3xl`. Metrics cards also differ: Backoffice uses `text-3xl`, Analytics and SIGAASync use `text-2xl`, and Suggestions uses `text-xl`. The hierarchy feels uneven for comparable dashboard data.  
   Concrete recommendation: define page-title, section-title, card-title, metric-label, and metric-value recipes, then apply them consistently. Prefer a reusable `MetricCard` for summary stats so Analytics, Backoffice, Suggestions, and SIGAASync share type size, icon placement, and spacing.

2. **Cards alternate between default shadcn styling and custom elevated/interactive styling.**  
   Affected files: `apps/web/src/pages/Dashboard.tsx`, `apps/web/src/pages/Login.tsx`, `apps/web/src/pages/Analytics.tsx`, `apps/web/src/pages/Backoffice.tsx`, `apps/web/src/pages/Suggestions.tsx`, `apps/web/src/pages/Admin.tsx`, `apps/web/tailwind.config.ts`, `apps/web/src/components/ui/card.tsx`.  
   Consistency impact: default `Card` uses `rounded-lg border bg-card shadow-sm`, while Dashboard/Login use `border-0 shadow-card`, Dashboard cards add hover lift/animation, and Admin/Chat use bordered inline item rows. The result is a mix of product-dashboard surfaces and more marketing-like animated cards.  
   Concrete recommendation: reserve elevated `shadow-card` and hover translation for truly clickable cards, keep static data cards bordered and restrained, and document one compact-card pattern for lists and metrics. For an academic/productivity tool, reduce decorative motion on repeated course cards unless it conveys interaction.

3. **Spacing and container widths are page-local instead of standardized.**  
   Affected files: `apps/web/src/pages/Dashboard.tsx`, `apps/web/src/pages/Admin.tsx`, `apps/web/src/pages/Analytics.tsx`, `apps/web/src/pages/Backoffice.tsx`, `apps/web/src/pages/Suggestions.tsx`, `apps/web/src/pages/Chat.tsx`, `apps/web/src/pages/SIGAASync.tsx`, `apps/web/tailwind.config.ts`.  
   Consistency impact: the app mixes `container mx-auto p-6`, `container mx-auto py-8 px-4`, `max-w-5xl`, `max-w-6xl`, `max-w-3xl`, and `w-72` sidebar rules. Similar admin/reporting pages therefore have different reading widths and edge spacing, especially on large screens and mobile.  
   Concrete recommendation: introduce shared layout primitives such as `PageContainer`, `DashboardGrid`, and `ContentRail` with fixed variants for standard, wide, and chat layouts. Use the Tailwind `container` padding token consistently instead of combining container and page-specific padding ad hoc.

4. **Icon color and status color usage sometimes bypasses theme tokens.**  
   Affected files: `apps/web/src/pages/Dashboard.tsx`, `apps/web/src/pages/Chat.tsx`, `apps/web/src/pages/Admin.tsx`, `apps/web/src/pages/SIGAASync.tsx`, `apps/web/src/index.css`, `apps/web/tailwind.config.ts`.  
   Consistency impact: the theme defines UFPB and semantic tokens, but pages still use raw `bg-blue-500`, `bg-green-50`, `bg-red-50`, `text-green-600`, `text-red-600`, and `bg-gray-500`. These hard-coded colors drift from light/dark mode tokens and weaken the UFPB visual system.  
   Concrete recommendation: map status states to semantic component variants or CSS tokens, and replace raw blue status/icon backgrounds with `primary`, `ufpb-blue`, `ufpb-light-blue`, `destructive`, `muted`, or dedicated success/warning tokens.

5. **Tabs use two different visual models.**  
   Affected files: `apps/web/src/pages/Dashboard.tsx`, `apps/web/src/pages/Admin.tsx`, `apps/web/src/components/ui/tabs.tsx`.  
   Consistency impact: Dashboard overrides `TabsList` into a full-width navigation bar with underline active states, while Admin uses the default pill/grid `TabsList`. Both are valid patterns, but they currently represent similar high-level navigation with unrelated visual language.  
   Concrete recommendation: define separate `PageTabs` and `SectionTabs` variants. Use underline tabs for app-level navigation and contained tabs for in-card or local workflows, then align Dashboard and Admin with those roles.

## Low-Impact Findings

1. **Page descriptions are hand-rolled instead of using `CardDescription` or a shared subtitle style.**  
   Affected files: `apps/web/src/pages/Analytics.tsx`, `apps/web/src/pages/Backoffice.tsx`, `apps/web/src/pages/Suggestions.tsx`, `apps/web/src/pages/Admin.tsx`, `apps/web/src/pages/SIGAASync.tsx`, `apps/web/src/components/ui/card.tsx`.  
   Consistency impact: SIGAASync uses `CardDescription`, while Backoffice/Admin/Analytics/Suggestions often place plain `<p className="text-sm text-muted-foreground">` in `CardHeader`. This is visually close today, but it spreads a semantic pattern across pages and makes future design changes harder.  
   Concrete recommendation: use `CardDescription` inside `CardHeader` and a shared page subtitle component outside cards.

2. **Icon-only buttons rely on `title` inconsistently and lack a common tooltip pattern.**  
   Affected files: `apps/web/src/pages/Dashboard.tsx`, `apps/web/src/pages/Admin.tsx`, `apps/web/src/pages/Chat.tsx`, `apps/web/src/components/ui/tooltip.tsx`.  
   Consistency impact: Dashboard icon buttons use `title` for Analytics, Suggestions, Backoffice, Admin, and Logout, but the Bell button has no visible or tooltip label; Chat and Admin back buttons also differ between icon-only and icon+text patterns.  
   Concrete recommendation: standardize icon-only actions with `Tooltip`, `aria-label`, and consistent `size="icon"` dimensions. Use icon+text buttons for primary navigation where space allows.

3. **NotFound page does not match the app tone or language.**  
   Affected files: `apps/web/src/pages/NotFound.tsx`.  
   Consistency impact: the 404 copy is English and generic, while the rest of the app is Portuguese and UFPB/SIGAA branded. It also uses a bare link instead of the shared `Button` component.  
   Concrete recommendation: localize copy to Portuguese, use the same page shell or centered auth-style treatment, and replace the anchor with a `Button` or link-styled button.

4. **Badge semantics are overloaded.**  
   Affected files: `apps/web/src/pages/Dashboard.tsx`, `apps/web/src/pages/Admin.tsx`, `apps/web/src/pages/Analytics.tsx`, `apps/web/src/pages/Backoffice.tsx`, `apps/web/src/pages/Suggestions.tsx`, `apps/web/src/components/ui/badge-variants.ts`.  
   Consistency impact: the same `secondary` and `outline` variants represent roles, counts, file types, status, priority, subject tags, AI state, and pagination-like overflow. Users cannot infer whether a badge is a status, category, count, or role from styling.  
   Concrete recommendation: add documented badge recipes for `role`, `status`, `count`, `subject`, and `priority`, built on existing variants or lightweight wrapper components.

## Recommended Fixes

1. Add shared layout primitives for authenticated pages: `AppHeader`, `PageContainer`, and `PageHeading`. Apply them first to Analytics, Backoffice, Suggestions, and SIGAASync to bring admin/reporting pages into the same shell as Dashboard/Admin/Chat.

2. Replace Admin native controls with shadcn `Select`, `Input`, and `Label`, and create a reusable file-upload control that preserves the current PDF/TXT affordance while matching focus, disabled, and spacing behavior.

3. Define reusable `MetricCard`, `EmptyState`, and `StatusNotice` components. Use them across Analytics, Backoffice, Suggestions, SIGAASync, and Admin to normalize card padding, title size, icon placement, loading, empty, and error states.

4. Remove or neutralize leftover Vite styles in `App.css`. Keep the app's typography, theme tokens, scrollbars, and base heading behavior in `index.css`.

5. Establish a small visual-language guide in code comments or component docs covering page heading scale, static vs interactive card elevation, badge meanings, icon-only button tooltip/label requirements, and semantic color token usage.
