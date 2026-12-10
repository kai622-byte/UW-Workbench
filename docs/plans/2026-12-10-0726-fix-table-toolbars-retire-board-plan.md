---
title: Work Queue Board Removal and Responsive Table Toolbars - Plan
type: fix
date: 2026-12-10
artifact_contract: ce-unified-plan/v1
product_contract_source: ce-plan-bootstrap
execution: code
---

# Work Queue Board Removal and Responsive Table Toolbars - Plan

## Goal Capsule

- **Objective:** Underwriters and other workbench users see a table-only Work queue with no layout switcher, and every table screen's filter and view-control toolbar wraps into clean left-aligned rows with no right-floating clusters, horizontal page overflow, or clipped column-chooser popovers at laptop and narrow browser widths.
- **Means:** Shared `TableToolbar` wrapper with `justify-between` two-group wrapping, viewport-aware `ColumnChooser` alignment and dismiss handling, `SavedViews` retired-key normalization with duplicate disambiguation, narrow-pane overflow hardening, and full removal of the Work queue board layout (KTD1, KTD2, KTD3, KTD4).
- **Authority hierarchy:** Product Contract requirements govern user-visible behavior; Planning Contract KTDs govern implementation mechanisms within those requirements; repository rules in `AGENTS.md`, `web/src/design-rules.test.ts`, and `scripts/ci/comment-policy.py` constrain every code and documentation edit.
- **Execution profile:** Single pull request touching `web/` and `docs/` only; no API, schema, permission, or migration changes.
- **Stop conditions:** Stop and ask the owner if any toolbar screen requires changing its filter inventory, control heights, or theme tokens, or if browser verification uncovers a contrast or layout violation that conflicts with `web/src/design-rules.test.ts`.
- **Completion owner:** Implementing agent finishes all five units, passes static checks, unit tests, and real-browser Playwright geometry verification on the workspace dev stack, and leaves the branch ready for review.

---

## Product Contract

### Summary

Retire the Work queue's `Table` / `Board by stage` layout switcher and board view completely, leaving a table-only queue where legacy `?layout=board` links and saved views open cleanly as the table. Replace the right-pushed `ml-auto` wrapping pattern across all nine workbench table toolbars with a shared responsive toolbar layout that keeps filters left and view controls right on wide screens and aligns wrapped view controls cleanly to the left edge below the filters on narrower screens. Update `docs/plan.md` and `docs/screens.md` to record both decisions.

### Problem Frame

The Work queue toolbar currently exposes a `Table` / `Board by stage` layout dropdown that is no longer wanted, taking toolbar width and maintaining a separate board presentation. Meanwhile, all nine table screens in the workbench lay out their filters and trailing action cluster (`SavedViews`, `ColumnChooser`, `ExportButton`, and inline actions) inside one `flex-wrap` row with `ml-auto` on the trailing cluster.

When a user narrows the browser window to 14-inch laptop or smaller widths, the trailing cluster wraps onto a second row while `ml-auto` keeps pushing that entire wrapped row to the far right edge. The result is an uneven staircase where row 1 sits flush-left with empty space on the right and row 2 floats flush-right with empty space on the left. Fixing that wrap to align left also exposes two latent defects in the shared table controls: `ColumnChooser` hardcodes `right-0` positioning (clipping left over the sidebar when wrapped flush-left), and retiring `layout` without updating `SavedViews` breaks matching and deletion for saved views created while board layout existed.

### Key Decisions

- **Retire Board by stage completely along with the Table dropdown** (session-settled: user-approved — chosen over hiding only the dropdown: removes dead UI code while keeping table fallback for old bookmarks and saved views). Governs R1, R2, R3.
- **Apply the responsive toolbar fix across all nine table toolbars** (session-settled: user-approved — chosen over fixing only the Work queue: removes identical staircase wrapping on Clearance, Deliveries, Rules, Profitability, Portfolio, Producers, Premises, and Loss runs). Governs R4, R6.
- **Split left/right on one row when wide, stack view controls flush-left underneath filters when narrow** (session-settled: user-approved — chosen over keeping right-aligned wrapping or forcing two rows at every width: keeps wide monitors compact while eliminating staggered wrapped rows). Governs R4, R5.

### Requirements

**Work queue layout retirement**

- R1. The Work queue renders no `Layout` selector (`Table` / `Board by stage`) and no `Board by stage` view; the queue renders only the shared `DataTable` (with manager bulk-assignment checkboxes and bar always available when the user holds `submission:assign`).
- R2. Navigating directly to `/queue?layout=board` (or with additional filters) renders the Work queue table without error, without activating `Clear filters`, and without opening `More filters`.
- R3. Saved views on the Work queue that were stored with `layout: "board"` apply cleanly as table views, strip `layout` from the applied address bar and from newly saved views, remain recognized as the active saved view so `Delete view` stays available, and delete the exact view the user selected even when another saved view shares the same non-layout parameters.

**Responsive table toolbars**

- R4. Across all nine workbench table toolbars (Work queue, Clearance, Ingestion Deliveries, CUO Rules, CUO Profitability, Portfolio / Operations FilterBar, Portfolio Producers, Property Premises, and Loss runs), when filters and view controls fit together on one row, filters align to the left edge and view controls align to the right edge.
- R5. When the available width is narrower than the combined single-line width of filters and view controls, the view controls wrap as a coherent group to a left-aligned row below the filters rather than floating to the right edge; when filters themselves exceed the container width, filters wrap left-to-right cleanly inside their own region above the left-aligned view controls.
- R6. When a screen passes no trailing view controls (such as `Operations` reusing `Portfolio`'s `FilterBar` with `screen={null}`), the toolbar renders no empty trailing container or phantom gap.

**Popover and narrow-pane containment**

- R7. Opening `ColumnChooser` aligns its popover within the visible viewport without overlapping the left navigation/topic sidebar or introducing horizontal page scroll (`scrollWidth <= clientWidth`), both when `Columns` sits near the right edge of a wide single-row toolbar and when it sits flush-left on a wrapped row.
- R8. An open `ColumnChooser` popover closes when the user clicks outside it or presses `Escape` (returning focus to the `Columns` summary control).
- R9. Narrow panes (including 768px CUO and Submission topic panes and 375px mobile viewports) produce no horizontal page overflow from table toolbars: search inputs stay full-width below the `sm` breakpoint, select boxes stay bounded to their container width, and inline forms (`SavedViews` naming form, `PremisesPanel` value-range form) and export error notices wrap within the pane.

**Documentation alignment**

- R10. `docs/plan.md` and `docs/screens.md` record the retirement of the Work queue board layout and the responsive table toolbar wrapping rule in the same branch, per `AGENTS.md`.

### Acceptance Examples

- AE1. Legacy board bookmark (Covers R1, R2)
  - **Given:** A signed-in underwriter or manager visits `/queue?tab=to_work&layout=board`.
  - **When:** The Work queue finishes loading.
  - **Then:** No `Layout` combobox is present, the `Work queue: To work` table renders its rows, `Clear filters` is absent, and managers still see row checkboxes and `BulkAssign`.
- AE2. Duplicate legacy board saved view deletion (Covers R3)
  - **Given:** A user has two saved Work queue views with identical filters, `"My queue"` (no `layout`) and `"My queue (board)"` (`layout: "board"`).
  - **When:** The user selects `"My queue (board)"` in `Saved views`, checks the URL, and clicks `Delete view`.
  - **Then:** The applied URL contains no `layout` parameter, `"My queue (board)"` remains selected rather than snapping to `"My queue"`, and clicking `Delete view` deletes `"My queue (board)"` while keeping `"My queue"`.
- AE3. Wide vs narrow Work queue toolbar alignment (Covers R4, R5)
  - **Given:** The Work queue is open at `1920x900` and then resized to `1280x900`.
  - **When:** The browser renders the toolbar at each width.
  - **Then:** At `1920x900`, the filter group and view-control group share one horizontal row with view controls flush-right; at `1280x900`, the view-control group sits below the filter group with its left edge aligned to the filter group's left edge and zero horizontal page scroll.
- AE4. Flush-left vs right-edge `ColumnChooser` containment (Covers R7, R8)
  - **Given:** `CUO Profitability` or `Portfolio Producers` (no `SavedViews`, so `Columns` is first in the right group) is open at a wide single-row width and at a wrapped width where `Columns` sits flush-left.
  - **When:** The user opens `Columns` at each width and then clicks outside or presses `Escape`.
  - **Then:** On the wide single-row layout the popover opens right-aligned inside the viewport (`right <= clientWidth`). On the wrapped flush-left layout it opens left-aligned inside `<main>` without overlapping the sidebar (`left >= button.left`). `documentElement.scrollWidth <= clientWidth` holds throughout, clicking outside or pressing `Escape` closes the popover, and `Escape` restores focus to `Columns`.
- AE5. `Operations` toolbar without view controls (Covers R6)
  - **Given:** A user opens `Operations`, which renders `FilterBar` with `screen={null}`.
  - **When:** The toolbar renders.
  - **Then:** Only the filter group container renders inside `TableToolbar`, with no empty right-hand sibling element.

### Scope Boundaries

**In scope**

- Removing the `Layout` select, `Board` component, and `board` state from `web/src/pages/WorkQueue.tsx`.
- Introducing a shared `TableToolbar` component and updating `SavedViews`, `ColumnChooser`, `ExportButton`, and `NativeSelect` to support clean responsive wrapping, retired saved-view keys, and viewport-safe popover placement.
- Migrating all nine table toolbars listed in R4 to `TableToolbar` (plus `flex-wrap` on `PremisesPanel`'s `ValueRange` form).
- Unit tests (`DataTable.test.tsx`, `WorkQueue.test.tsx`), Playwright responsive geometry tests, and `docs/plan.md` / `docs/screens.md` updates.

**Out of scope / Non-goals**

- Top navigation bar (`AppShell`), queue tabs, table column widths, `More filters` field inventory, backend routes, and database migrations.
- Non-toolbar `ml-auto` layouts (card/section headers on `Approvals`, `Email`, `cuo/guide`, `cuo/walkthrough`, `cuo/skills`, `cuo/endorsements`, `submission/triage`, `submission/handoff`, `submission/property/buildings`, and form-row inputs).
- **Considered and not built — mount-time `?layout=board` URL rewrite:** Stripping `?layout=board` in a `useEffect` on `WorkQueuePage` mount was judged unnecessary. Legacy bookmarks already render the table, `layout` is absent from `FILTER_KEYS` and `QueueQuery`, `SavedViews` strips `layout` on apply and save, and leaving unknown query params untouched matches `web/src/pages/submission/layout.tsx` topic-alias handling without extra render/history churn. Revisit only if users copy and redistribute old `?layout=board` URLs and ask for canonicalized links.
- **Considered and not built — raising `SubmissionPage` sticky header `z-index`:** Both `ColumnChooser` and `SubmissionPage`'s sticky header use `z-10`, which is pre-existing and now mitigated because outside clicks and `Escape` dismiss `ColumnChooser`. Revisit only if scrolling while `Columns` is intentionally held open becomes a reported issue.
- **Considered and not built — `window` `resize` re-alignment while `ColumnChooser` stays open:** Alignment recomputes on every open, a drag-resize while holding `<details>` open is immediately visible and dismissed with one click or `Escape`, and adding a `resize` listener later touches only local UI state with no stored-data or interface lock-in. Revisit only if users resize windows with `Columns` held open and report stale alignment.

#### Deferred to Follow-Up Work

- Rebuilding the static HTML role manuals (`docs/manual/underwriting_manager.html`, `docs/manual/underwriting_manager/slides/queue.html`, `docs/manual/reports/underwriting_manager.md`), which still mention `Board by stage`; per `docs/plan.md` points 68 and 74, role manuals are regenerated from a click-through on `main` after merge.

---

## Planning Contract

### Key Technical Decisions

- KTD1. **Shared `TableToolbar` in `web/src/components/DataTable.tsx` using two-group Flexbox `justify-between`** (session-settled: user-approved — instantiates the settled cross-screen wrapping rule for R4, R5, R6).
  - Outer wrapper uses `flex flex-wrap items-center justify-between gap-2`, left group uses `flex min-w-0 max-w-full flex-wrap items-center gap-2 max-sm:w-full`, and right group (`flex min-w-0 max-w-full flex-wrap items-center gap-2`) renders only when `actions` is truthy.
  - Because CSS Flexbox `justify-between` aligns a single item on a wrapped line to `flex-start`, the right group stays flush-right on a single-row wide screen and automatically snaps flush-left on row 2 when wrapped — with zero JS measurement and zero `setState` in `useEffect`.
  - Adding `max-sm:w-full` on the left group preserves existing `<640px` full-width search boxes (`w-full sm:w-64` / `sm:w-72`) that would otherwise shrink-to-fit inside a nested flex child.
  - Accepted visual tradeoff: `Portfolio`'s `FilterBar` (11 selects, ~1500px single-line width) moves from 2 rows to 3 rows at 1440px and 1280px (and 3 to 4 rows at 1024px) because `SavedViews` drops below the wrapped selects rather than sharing row 2 on the right, which matches every other toolbar and keeps the `SavedViews` naming form from colliding with filters.
  - A bake-off was not needed because `TableToolbar` is a thin, reversible CSS wrapper with no data-model or external-interface lock-in.

- KTD2. **Retire `Board` completely and add `retiredKeys` plus `pickedId` disambiguation to `SavedViews`** (session-settled: user-approved — instantiates R1, R2, R3).
  - Delete `Board`, `board`, the `Layout` `NativeSelect`, and the board error/render branch from `web/src/pages/WorkQueue.tsx`, leaving `BulkAssign` gated solely by `canAssign`.
  - Extend `SavedViews` in `web/src/components/DataTable.tsx` with `retiredKeys?: readonly string[]` (passed as `retiredKeys={["layout"]}` from `WorkQueue.tsx`), dropping `page` and every retired key before `statedKeys` normalization in both `statedNow` (comparison and save) and `statedThen` (comparison and `url.replace`).
  - Track `pickedId` in local state (set on select change and save success, cleared when resetting to placeholder) and resolve `current` as `matching.find((v) => v.id === pickedId) ?? matching[0]` so duplicate legacy views differing only by `layout: "board"` stay selected and delete the exact chosen view.

- KTD3. **Synchronous viewport-aware `ColumnChooser` alignment plus outside-click and `Escape` dismissal** (governs R7, R8).
  - Extract a pure `chooseAlign(rect, clientWidth)` helper (popover width `224px`, `16px` viewport margin, fallback to `"left"` when `clientWidth <= 0` in jsdom, choosing the roomier side on ultra-narrow viewports) and apply `left-0` or `right-0` alongside `max-w-[calc(100vw-2rem)] max-h-80 overflow-y-auto`.
  - Compute and update alignment synchronously inside `<summary onClick>` before `<details>` opens to eliminate the 1-frame asynchronous `<details onToggle>` paint flash that can trip Bombadil's `noSidewaysPageScroll` invariant, while keeping `<details onToggle>` for keyboard/programmatic opens.
  - When `open` is true, register `document` `pointerdown` (close on outside click) inside one `useEffect` with paired cleanup (StrictMode-safe and compliant with `eslint-plugin-react-hooks` v7 since state updates occur only inside event callbacks), plus `<details onKeyDown>` closing on `Escape` and restoring focus to `<summary>`.

- KTD4. **Narrow-pane overflow hardening on shared controls and `ValueRange`** (governs R9).
  - Add `min-w-0 max-w-full` to `NativeSelect`'s outer wrapper (`web/src/components/ui/native-select.tsx`) so long option labels never force horizontal overflow inside ~288–296px CUO/Submission panes at 768px.
  - Change `SavedViews` and `ExportButton` root elements from `<span>` to `<div className="inline-flex min-w-0 max-w-full flex-wrap items-center gap-2">` (eliminating invalid block-in-`<span>` nesting for `<form>`, `<div>`, and `<p>` error notices), add `flex-wrap max-w-full` to `SavedViews`'s naming `<form>` (and `max-w-full` to its `w-44` input), and add `flex-wrap max-w-full` to `PremisesPanel`'s `ValueRange` `<form>`.

- KTD5. **Dual verification: Vitest for state/semantics and Playwright bounding-box checks against the dev stack for layout** (governs R1–R9).
  - Grounded in `docs/solutions/ui-bugs/blob-url-revoked-under-strict-mode.md`: jsdom cannot verify real Flexbox wrapping or viewport clipping, and the Vite dev server runs `<StrictMode>` where effects double-invoke.
  - Unit tests cover `TableToolbar` structure, `SavedViews` `retiredKeys` and `pickedId` deletion, `ColumnChooser` `chooseAlign` / outside-click / `Escape`, and `WorkQueue` retired-board behavior; Playwright tests against the running dev stack assert real `getBoundingClientRect()` coordinates and `scrollWidth <= clientWidth` across wide and narrow viewports.

### High-Level Technical Design

The shared toolbar wraps filters (`L`) and optional view controls (`R`) inside one `justify-between` flex container (`C`) with gap `g`, delegating single-row vs two-row left alignment directly to CSS Flexbox line breaking:

```mermaid
flowchart TB
  Start["TableToolbar width C (left L, right R, gap g)"] --> HasActions{"actions provided?"}
  HasActions -->|no| OnlyLeft["Render left group only (min-w-0 max-w-full flex-wrap max-sm:w-full)"]
  HasActions -->|yes| CheckWidth{"Viewport >= sm and L + g + R <= C?"}
  CheckWidth -->|yes| SingleRow["Single row: left flush-left, right flush-right"]
  CheckWidth -->|no| CheckLeft{"L <= C and viewport >= sm?"}
  CheckLeft -->|yes| TwoRows["Row 1: filters flush-left; Row 2: actions flush-left"]
  CheckLeft -->|no| MultiRow["Filters wrap flush-left (full-width Search below sm); actions flush-left below"]
```

`ColumnChooser` decides popover alignment before paint and dismisses cleanly on outside click or `Escape`:

```mermaid
flowchart TB
  Trigger["User opens Columns (summary click or keyboard toggle)"] --> Measure["Read details bounding rect and clientWidth"]
  Measure --> FitLeft{"rect.left + 224 <= clientWidth - 16?"}
  FitLeft -->|yes| AlignLeft["Align popover left-0 (clears left sidebar on wrapped rows)"]
  FitLeft -->|no| FitRight{"rect.right - 224 >= 16?"}
  FitRight -->|yes| AlignRight["Align popover right-0 (clears right viewport edge on wide rows)"]
  FitRight -->|no| MoreSpace["Choose roomier side (bounded by max-w calc 100vw - 2rem)"]
  AlignLeft --> OpenState["Open state active: outside pointerdown or Escape closes"]
  AlignRight --> OpenState
  MoreSpace --> OpenState
```

### System-Wide Impact

| Surface | Files | Impact |
|---|---|---|
| Shared table primitives | `web/src/components/DataTable.tsx`, `web/src/components/ui/native-select.tsx` | Adds `TableToolbar`, `SavedViews` `retiredKeys` + `pickedId`, viewport-aware `ColumnChooser`, `flex-wrap` on `ExportButton`, and `min-w-0 max-w-full` on `NativeSelect`. |
| Work queue | `web/src/pages/WorkQueue.tsx` | Removes `Board`, `board`, and `Layout` select; migrates toolbar to `TableToolbar`; passes `retiredKeys={["layout"]}` to `SavedViews`. |
| Eight sibling table screens | `Clearance.tsx`, `Ingestion.tsx`, `cuo/rules/table.tsx`, `cuo/profitability.tsx`, `portfolio/index.tsx`, `portfolio/producers.tsx`, `submission/property/premises.tsx`, `submission/risk/loss-runs.tsx` | Uniform `TableToolbar` migration; `PremisesPanel` `ValueRange` adds `flex-wrap max-w-full`; `Operations` (`screen={null}`) passes `actions={undefined}`. |
| Design & comment guards | `web/src/design-rules.test.ts`, `scripts/ci/comment-policy.py`, `web/bombadil/workbench.ts` | All classes must remain token/rule compliant; no dated owner attributions or PR narratives in `.ts`/`.tsx` comments; `noSidewaysPageScroll` protected across desktop widths. |
| Governance docs | `docs/plan.md`, `docs/screens.md` | Records owner decision retiring board layout and adopting left-aligned responsive toolbar wrapping. |

### Risks & Dependencies

| Risk | Impact | Mitigation |
|---|---|---|
| `ColumnChooser` 1-frame overflow flash if measured only in async `onToggle` | Fails Bombadil `noSidewaysPageScroll` and flickers visibly | Measure synchronously in `<summary onClick>` before `<details>` opens, plus `onToggle` for keyboard opens (KTD3). |
| Duplicate saved views differing only by `layout: "board"` | Selecting the board view snaps to the table view and `Delete view` deletes the wrong record | Track `pickedId` in `SavedViews` alongside `retiredKeys` normalization (KTD2) and cover with a dedicated unit test. |
| `Portfolio` `FilterBar` gains one row (2 -> 3 rows at 1440/1280px) | Slightly taller header area above Portfolio tabs | Accepted tradeoff of consistent two-group wrapping (KTD1); confirm cleanly in browser screenshots during review. |
| `scripts/ci/comment-policy.py` failure in CI | Blocks `make check` if dated owner attributions appear in `.ts`/`.tsx` comments | Keep dated owner attributions strictly in `docs/plan.md` and `docs/screens.md`; write only concise domain/constraint comments in TypeScript. |
| `eslint-plugin-react-hooks` v7 & React `<StrictMode>` | Fails lint if `setState` runs synchronously inside `useEffect`, or leaks listeners on dev server | Update state only in event callbacks (`onClick`, `onToggle`, `pointerdown`, `onKeyDown`) and pair listener setup/teardown inside one `useEffect`. |

### Sources & Research

- `web/src/components/DataTable.tsx` — existing shared table module (`ColumnChooser`, `ExportButton`, `SavedViews`, `statedKeys`, `sameState`, `Pager`).
- `web/src/pages/WorkQueue.tsx` — `Board` component, `board` state, `Layout` `NativeSelect`, `BulkAssign`, `ScoreCell` anchor-rect measurement pattern, `#more-filters` sibling panel.
- `web/src/components/AppShell.tsx` — `StandingSwitchControl` `Escape`-to-close and focus-return pattern; main sidebar layout at `md:` breakpoint.
- `web/src/lib/url-state.ts` and `web/src/pages/submission/layout.tsx` — URL state persistence and legacy-alias handling conventions.
- `web/bombadil/workbench.ts` — `noSidewaysPageScroll` invariant checked at `>=1024px`.
- `docs/solutions/ui-bugs/blob-url-revoked-under-strict-mode.md` — repo ESLint rule forbidding `setState` in `useEffect`, `<StrictMode>` dev-server behavior, and need for real-browser geometry assertions over jsdom-only checks.

---

## Implementation Units

### U1. Shared TableToolbar, SavedViews retired-key handling, and viewport-aware ColumnChooser

- **Goal:** Provide the shared responsive `TableToolbar` primitive, upgrade `SavedViews` to retire obsolete URL keys safely (including duplicate disambiguation), make `ColumnChooser` viewport-safe and keyboard/outside-click dismissible, and prevent narrow-pane overflow in `NativeSelect` and `ExportButton`.
- **Requirements:** R3, R4, R5, R6, R7, R8, R9
- **Dependencies:** None
- **Files:**
  - Modify: `web/src/components/DataTable.tsx`
  - Modify: `web/src/components/ui/native-select.tsx`
  - Modify: `web/src/components/DataTable.test.tsx`
- **Approach:**
  1. Export `TableToolbar` from `web/src/components/DataTable.tsx` per KTD1, rendering the left filter group (`min-w-0 max-w-full flex-wrap items-center gap-2 max-sm:w-full`) and omitting the right group wrapper whenever `actions` is falsy.
  2. Update `SavedViews` per KTD2 and KTD4: add `retiredKeys?: readonly string[]`, strip `page` and retired keys before applying `statedKeys` in both `statedNow` and `statedThen`, track `pickedId` to disambiguate identical post-strip saved views (updating on select change and save success), switch root wrapper from `<span>` to `<div>` with `min-w-0 max-w-full flex-wrap`, and add `flex-wrap max-w-full` to the naming `<form>` (plus `max-w-full` on its input).
  3. Update `ColumnChooser` per KTD3: add pure `chooseAlign` helper, compute alignment synchronously in `<summary onClick>` and on `<details onToggle>` for keyboard opens, add `max-w-[calc(100vw-2rem)] max-h-80 overflow-y-auto`, close on outside `pointerdown` (paired add/remove in one `useEffect`), and close on `Escape` returning focus to `<summary>`.
  4. Update `ExportButton` root wrapper from `<span>` to `<div className="inline-flex min-w-0 max-w-full flex-wrap items-center gap-2">` and add `min-w-0 max-w-full` to `NativeSelect`'s outer `<div>` in `web/src/components/ui/native-select.tsx` per KTD4.
  5. Keep all new comments compliant with `scripts/ci/comment-policy.py` and classes compliant with `web/src/design-rules.test.ts`.
- **Patterns to follow:** `ScoreCell` bounding-rect measurement in `web/src/pages/WorkQueue.tsx`; `StandingSwitchControl` `Escape` + focus return in `web/src/components/AppShell.tsx`; existing `statedKeys` evolution pattern in `web/src/components/DataTable.tsx`.
- **Test scenarios:** Unit tests in `web/src/components/DataTable.test.tsx` (catches component DOM structure, `retiredKeys`/`pickedId` logic, `chooseAlign` math, and keyboard/outside-click dismissal; misses real CSS Flexbox wrapping and browser viewport scroll, which U4 covers):
  - `TableToolbar` renders both left and right containers when `actions` is supplied, and renders only the left container when `actions` is omitted or `null`.
  - `SavedViews` with `retiredKeys={["layout"]}` strips `layout` from `url.replace` when applying an old `{ tab: "to_work", layout: "board" }` view while keeping that view selected and showing `Delete view`.
  - `SavedViews` strips `layout` from the payload passed to `api.saveView` when saving while `?layout=board` is in the URL.
  - `SavedViews` with two views differing only by retired `layout: "board"` (`"My queue"` and `"My queue (board)"`) keeps `"My queue (board)"` selected when chosen and passes its ID to `api.deleteView` rather than deleting `"My queue"` (Covers AE2).
  - `chooseAlign` returns `"left"` when popover fits rightward, `"right"` when near the right edge, `"left"` on `clientWidth === 0` (jsdom), and the roomier side when neither side has `224px` + margin.
  - Opening `ColumnChooser` and clicking outside closes `<details>`; pressing `Escape` closes `<details>` and restores focus to the `Columns` summary.
- **Verification:** `DataTable.test.tsx` and `design-rules.test.ts` pass, TypeScript typechecks cleanly, and ESLint passes with zero react-hooks or react-refresh errors.

### U2. Retire Work queue Board layout and adopt TableToolbar

- **Goal:** Remove the `Table` / `Board by stage` dropdown and `Board` view from the Work queue, wire `TableToolbar` and `retiredKeys={["layout"]}`, and keep `BulkAssign` and `#more-filters` working seamlessly.
- **Requirements:** R1, R2, R3, R4, R5
- **Dependencies:** U1
- **Files:**
  - Modify: `web/src/pages/WorkQueue.tsx`
  - Modify: `web/src/pages/WorkQueue.test.tsx`
- **Approach:**
  1. Remove the private `Board` component, the `board` derived boolean, the `Layout` `NativeSelect`, the `board && queue.isError` notice, and the `board ? ... : ...` render branch in `web/src/pages/WorkQueue.tsx` per KTD2.
  2. Simplify `BulkAssign` gating to `canAssign` and render `<DataTable>` unconditionally.
  3. Replace the toolbar `<div>` and `<span className="ml-auto ...">` with `<TableToolbar className="mt-4" actions={...}>`, keeping the `#more-filters` sibling `<div>` immediately below `<TableToolbar>` so `aria-controls="more-filters"` stays intact.
  4. Pass `retiredKeys={["layout"]}` to `<SavedViews screen="queue" url={url} statedKeys={statedKeys} retiredKeys={RETIRED_VIEW_KEYS} />`.
- **Patterns to follow:** Existing `statedKeys` constant conventions and `WorkQueue.test.tsx` Vitest setup (mocking `api.views`, `api.saveView`, `api.deleteView`, and `MemoryRouter` initial entries).
- **Test scenarios:** Unit tests in `web/src/pages/WorkQueue.test.tsx` (catches removed selector, `/queue?layout=board` fallback, `BulkAssign` availability, and queue-specific `SavedViews` interaction with `statedKeys` + `retiredKeys` + `useUrlSearch`; misses real CSS layout geometry, covered by U4):
  - Work queue renders no combobox named `Layout` and no `Board by stage` option.
  - Opening `/queue?tab=to_work&layout=board` renders the `Work queue: To work` table, hides `Clear filters`, keeps `More filters` collapsed, and renders manager row checkboxes when the user has `submission:assign` (Covers AE1).
  - Applying an existing saved view containing `{ tab: "to_work", layout: "board" }` (including mid-search before debounce completes) renders the table, removes `layout` from the URL, keeps the saved view selected with `Delete view` visible, and preserves historical `statedKeys` (`underwriter`, `hide`).
  - Saving a new view while visiting `/queue?layout=board` omits `layout` from the saved state payload.
  - When `"My queue"` and `"My queue (board)"` both exist, selecting `"My queue (board)"` and clicking `Delete view` deletes `"My queue (board)"` (Covers AE2).
- **Verification:** All existing and new tests in `WorkQueue.test.tsx` pass, with zero unused imports or references to `Board` or `board` remaining in `web/src/`.

### U3. Migrate the remaining eight table toolbars to TableToolbar

- **Goal:** Replace the `ml-auto` trailing cluster in all eight remaining workbench table toolbars with `TableToolbar` and make `PremisesPanel`'s `ValueRange` form wrap cleanly inside narrow topic panes.
- **Requirements:** R4, R5, R6, R9
- **Dependencies:** U1
- **Files:**
  - Modify: `web/src/pages/Clearance.tsx`
  - Modify: `web/src/pages/Ingestion.tsx`
  - Modify: `web/src/pages/cuo/rules/table.tsx`
  - Modify: `web/src/pages/cuo/profitability.tsx`
  - Modify: `web/src/pages/portfolio/index.tsx`
  - Modify: `web/src/pages/portfolio/producers.tsx`
  - Modify: `web/src/pages/submission/property/premises.tsx`
  - Modify: `web/src/pages/submission/risk/loss-runs.tsx`
  - Create: `web/src/pages/Operations.test.tsx`
  - Verify existing tests: `web/src/pages/cuo/rules/table.test.tsx`, `web/src/pages/portfolio/producers.test.tsx`, `web/src/pages/submission/property/premises.test.tsx`, `web/src/pages/submission/risk/loss-runs.test.tsx`
- **Approach:**
  1. `web/src/pages/Clearance.tsx`: wrap search input and `SavedViews`/`ColumnChooser`/`ExportButton` in `<TableToolbar className="mt-4" actions={...}>`.
  2. `web/src/pages/Ingestion.tsx` (`DeliveriesSection`): wrap search + Status select and `SavedViews`/`ColumnChooser`/`ExportButton` in `<TableToolbar actions={...}>`.
  3. `web/src/pages/cuo/rules/table.tsx`: wrap search + Set/Result/Line selects + conditional `Clear filters` and `actions` (live rule count, `SavedViews`, `ColumnChooser`, `ExportButton`, conditional `Add a rule`) in `<TableToolbar actions={...}>`.
  4. `web/src/pages/cuo/profitability.tsx`: wrap search + Line/State/Tier selects and `ColumnChooser`/`ExportButton` in `<TableToolbar actions={...}>`.
  5. `web/src/pages/portfolio/index.tsx` (`FilterBar`): wrap the filter selects, conditional custom date inputs, and `Reset` button as children, passing `actions={screen ? <SavedViews screen={screen} url={url} /> : undefined}` so `Operations` (`screen={null}`) omits the right container (Covers AE5).
  6. `web/src/pages/portfolio/producers.tsx`: wrap the `Brokers | Offices | Producers` `<nav>` + search input and `ColumnChooser`/`ExportButton` in `<TableToolbar actions={...}>`.
  7. `web/src/pages/submission/property/premises.tsx`: wrap State/City/Sprinklered selects + `<ValueRange>` + `Clear filters` and `actions` (`Add a premises`, `SavedViews`, `ColumnChooser`, `ExportButton`) in `<TableToolbar actions={...}>`; add `flex-wrap max-w-full` to `ValueRange`'s `<form>`.
  8. `web/src/pages/submission/risk/loss-runs.tsx`: wrap search + `Add a claim` + review link + `<Loading>` and `SavedViews`/`ColumnChooser`/`ExportButton` in `<TableToolbar actions={...}>`.
- **Patterns to follow:** `TableToolbar` usage established in U2 (`WorkQueue.tsx`), preserving every page's existing top margin (`mt-4` on `Clearance`, parent `space-y-*` elsewhere) and accessible roles/labels.
- **Test scenarios:** New `web/src/pages/Operations.test.tsx` plus existing unit suites (`cuo/rules/table.test.tsx`, `portfolio/producers.test.tsx`, `submission/property/premises.test.tsx`, `submission/risk/loss-runs.test.tsx`) and `web/src/design-rules.test.ts` (catches role/label regressions, `Operations` `FilterBar` conditional `actions` omission, and theme/design-rule compliance; misses real browser wrapping geometry, covered by U4):
  - All existing toolbar interaction tests across Rules, Producers, Premises, and Loss runs pass unchanged.
  - `Operations.test.tsx` renders `OperationsPage` (which passes `screen={null}` to `FilterBar`) and asserts `Saved views` is absent and `TableToolbar` renders only its single left filter container with no empty trailing wrapper (Covers AE5).
  - No `ml-auto` remains on any of the nine migrated table toolbars.
- **Verification:** `web/src/pages/Operations.test.tsx`, the full `web/` Vitest suite, typecheck, lint, and production build pass cleanly.

### U4. Playwright responsive toolbar, popover, and retired-board verification

- **Goal:** Prove real rendered geometry, left-aligned wrapping, zero sideways scroll, viewport-contained `ColumnChooser` alignment, and retired `?layout=board` handling in Chromium against the running workspace dev stack (under React `<StrictMode>`).
- **Requirements:** R1, R2, R4, R5, R7, R8, R9
- **Dependencies:** U2, U3
- **Files:**
  - Create: `web/e2e/table-toolbars.spec.ts`
- **Execution note:** Real-browser Playwright geometry checks against the running workspace dev stack are the decisive verification for responsive wrapping and popover containment; also capture visual screenshots at wide and narrow widths for owner review per `AGENTS.md`.
- **Approach:**
  1. Add a focused Playwright spec `web/e2e/table-toolbars.spec.ts` reusing `signIn` and `everyonesQueue` from `web/e2e/helpers.ts`, testing against `E2E_BASE_URL` at concrete viewports (`1920x900`, `1280x900`, `1024x900`, `768x900`, `375x812`) without mutating persisted data.
  2. Measure `getBoundingClientRect()` on the first filter control and first view control (`Saved views` or `Columns`) to prove single-row right alignment at wide widths and flush-left alignment (`|actions.x - filters.x| <= 2` and `actions.y > filters.y`) when wrapped.
  3. Open `ColumnChooser` and assert concrete viewport and trigger-relative bounds: when `Columns` sits flush-left on a wrapped row, assert `fieldset.left >= button.left` and `fieldset.right <= clientWidth` (catching secondary-sidebar overlap on `CUO Profitability`, where `<nav aria-label="Panels">` sits inside `<main>`); on a wide single-row toolbar, assert `fieldset.left >= main.left` and `fieldset.right <= clientWidth`; assert `documentElement.scrollWidth <= documentElement.clientWidth` and confirm outside click and `Escape` close it cleanly.
- **Patterns to follow:** `web/e2e/triage.spec.ts` and `web/e2e/helpers.ts` sign-in and locator patterns; `web/bombadil/workbench.ts` `noSidewaysPageScroll` check (`scrollWidth <= clientWidth`).
- **Test scenarios:** Playwright Chromium tests in `web/e2e/table-toolbars.spec.ts` (catches actual CSS Flexbox wrapping, right-edge/left-edge popover clipping, secondary-sidebar overlap, mobile `<640px` search expansion, StrictMode listener bugs, and horizontal page scroll; misses unit-level duplicate saved-view deletion, covered by U1/U2):
  - Work queue at `1920x900`: no `Layout` selector; filters and view controls share one row (`|actions.y - filters.y| <= 8`), view controls align near the right edge, and `scrollWidth <= clientWidth` (Covers AE3).
  - Work queue at `1280x900` and `1024x900`: view controls wrap below filters (`actions.y > filters.y`) flush-left (`|actions.x - filters.x| <= 2`), expanding `More filters` and opening `Save this view` keep `scrollWidth <= clientWidth`, and visiting `/queue?tab=to_work&layout=board` renders the table (Covers AE1, AE3).
  - `CUO Profitability` (wraps at `1280x900` and below; single-row at `1920x900`) and `Portfolio Producers` (single-row at `1280x900`, wraps at `768x900`): opening `Columns` on the wrapped flush-left row satisfies `fieldset.left >= button.left` and `fieldset.right <= clientWidth`; on the wide single-row toolbar satisfies `fieldset.left >= main.left` and `fieldset.right <= clientWidth` with zero horizontal overflow; clicking outside closes it, and reopening then pressing `Escape` closes it and returns focus to `Columns` (Covers AE4).
  - Narrow-pane check on `CUO Rules` and a submission's `Premises` topic (with `ValueRange`) at `768x900`: toolbar controls, `ValueRange`, and opening `Save this view` stay within the viewport with `scrollWidth <= clientWidth`.
  - Mobile check at `375x812` on Work queue, `Clearance`, and a submission's `Premises` topic: search inputs span the full toolbar width below the `sm` breakpoint, wrapped `SavedViews` naming and `ValueRange` forms stay inside the viewport, opening `Columns` stays within `[0, clientWidth]`, and `scrollWidth <= clientWidth`.
- **Verification:** `web/e2e/table-toolbars.spec.ts` and the full Playwright suite pass against the workspace stack, and manual screenshot review confirms clean alignment across widths.

### U5. Update workbench plan and screen wireframe documentation

- **Goal:** Record the retirement of the Work queue board layout and the responsive table toolbar wrapping convention in `docs/plan.md` and `docs/screens.md` in the same branch, per `AGENTS.md`.
- **Requirements:** R10
- **Dependencies:** U2, U3
- **Files:**
  - Modify: `docs/plan.md`
  - Modify: `docs/screens.md`
- **Approach:**
  1. In `docs/plan.md`, add point 75 in Section 14 recording the owner's decision of 10 December 2026 to retire the Work queue's `Board by stage` layout and `Layout` dropdown (legacy `?layout=board` links and saved views open as the table, and saved views ignore the retired key) and to stack wrapped table toolbars left-aligned under their filters across all table screens (with viewport-safe `ColumnChooser` alignment); add a brief cross-reference in Step 5 where the queue's board layout is listed.
  2. In `docs/screens.md`, update Section 2 (Work queue) to note that bulk assigning is built, the board layout was retired, and table toolbars across the workbench keep filters left and view controls right on wide screens and drop view controls flush-left below the filters when narrowed; update the closing table row for `Board layout, bulk actions` accordingly.
- **Patterns to follow:** Prose style and dated owner-decision format of Section 14 points 66–74 in `docs/plan.md` and Section 2 / closing table in `docs/screens.md`.
- **Test scenarios:** Test expectation: none -- documentation-only update verified by reviewing rendered markdown and confirming `scripts/ci/comment-policy.py` and `make check` remain green.
- **Verification:** Both documents accurately describe the table-only Work queue and responsive toolbar wrapping with no contradictions against implemented behavior.

---

## Verification Contract

| Check | Command | What it proves |
|---|---|---|
| Comment policy | `uv run python scripts/ci/comment-policy.py` | No dated owner attributions, PR narratives, or banned comment patterns in `.ts`/`.tsx` files. |
| Web static checks & unit tests | `cd web && pnpm lint && pnpm typecheck && pnpm test && pnpm build` | ESLint v7 hook rules, TypeScript 6.x types, Vitest unit tests (`DataTable.test.tsx`, `WorkQueue.test.tsx`, `design-rules.test.ts`, and all screen tests), and production bundle. |
| Full repo check | `make check` | Matches CI across Python and web lint, typecheck, and unit tests. |
| Browser E2E (workspace stack) | `cd web && E2E_BASE_URL=http://localhost:<web port> pnpm test:e2e` | Real Chromium rendering under Vite dev server `<StrictMode>`, toolbar wrapping geometry, `ColumnChooser` bounds, zero sideways scroll, and legacy `?layout=board` handling. |
| Visual screenshot inspection | Playwright screenshots against workspace stack at 1920, 1440, 1280, 1024, 768, 375 widths | Confirms visual alignment on Work queue, Clearance, Portfolio, CUO Profitability/Rules, and Premises (`AGENTS.md` browser verification rule). |

---

## Definition of Done

**Global criteria**

- All five units (`U1`–`U5`) are implemented in one pull request with zero API, schema, permission, or migration changes.
- Every command in the Verification Contract passes on the branch against the running workspace stack.
- Real-browser visual inspection confirms clean toolbar stacking and viewport-contained `ColumnChooser` popovers on wide, laptop, and narrow window sizes.
- Dead-end and abandoned-attempt code is removed: no leftover `Board` helper, unused imports, dead `?layout=` branches, or stale `ml-auto` table toolbar spans remain in the diff.

**Per-unit completion**

| Unit | Done signal |
|---|---|
| U1 | `TableToolbar`, `SavedViews` `retiredKeys` + `pickedId`, viewport-aware `ColumnChooser` with outside-click/`Escape` dismiss, and narrow-pane wrapping fixes pass `DataTable.test.tsx`, `design-rules.test.ts`, lint, and typecheck. |
| U2 | Work queue has no `Layout` selector or `Board` code, renders table on `/queue?layout=board`, and passes all `WorkQueue.test.tsx` scenarios including duplicate legacy view deletion. |
| U3 | All eight remaining table screens use `TableToolbar` (with `Operations` omitting empty actions and `PremisesPanel` `ValueRange` wrapping cleanly) and existing screen unit tests pass. |
| U4 | `web/e2e/table-toolbars.spec.ts` and the existing Playwright suite pass against the local workspace stack with verified bounding-box geometry and zero horizontal overflow. |
| U5 | `docs/plan.md` (Step 5 + Section 14 point 75) and `docs/screens.md` (Section 2 + closing table) reflect the retired board layout and shared responsive toolbar behavior. |
