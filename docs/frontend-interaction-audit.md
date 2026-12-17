# Frontend interaction audit

Every visible control in the Cottage Document Intelligence frontend, what it does, which API it depends on, and how it was checked. Written 2026-12-17, after the navy and orange redesign; updated the same day after the UI refinement (compact dashboard with charts, 64 px icon rail, loading states).

**Implementation status.** *Implemented*: works against the real API. *Partially Implemented*: works, with a stated gap. *Not Supported*: the backend has no endpoint for it, so the control is left out of the UI or disabled with an explanation. *Not Implemented*: the backend supports it and the UI does not.

**Test result.** *Passed*: exercised and passing in one of two browser scripts run in headless Chromium against the live Docker stack, or in the frontend unit tests (`frontend/tests/`, 16 passed). `scripts/ui_interaction_check.js`: 25 of 25 checks passed, 0 console errors, 0 failed requests. `scripts/ui_refinement_check.js`: 40 of 40 passed; its one console error and its failed requests were the ones it forced on purpose (a 503 from `/stats`, aborted script chunks). Output of both is in [test_results.md](test_results.md). *Not Tested*: built and type-checked, not exercised by a test or browser run.

All API paths are under `/api/v1` unless shown otherwise.

## App shell

| Page | Component | Expected Behavior | Backend Dependency | Implementation Status | Test Result |
|---|---|---|---|---|---|
| All | Sidebar collapse toggle (desktop, 1024 px and up) | Width animates 248 px to a 64 px icon rail over 280 ms (`cubic-bezier(0.4, 0, 0.2, 1)`); labels fade; icons stay at x = 32 px throughout; main area widens; `aria-expanded` and the label ("Collapse sidebar" / "Expand sidebar") follow the state | None | Implemented | Passed (mid-transition width 129 px, icon x unchanged) |
| All | Icon rail (collapsed) | All 8 links stay visible and usable (48 px wide, centred icons); group headings become thin dividers and stay readable to screen readers; brand mark and footer icon stay visible; active link keeps its background and orange indicator | None | Implemented | Passed |
| All | Rail tooltips | Hover or keyboard focus on a rail link shows its label to the right; no tooltips while expanded | None | Implemented | Passed (hover and Tab) |
| All | Sidebar state persistence | Expanded or collapsed state kept in `localStorage` (`cdi.sidebar`), applied before first paint and kept across navigation | None | Implemented | Passed (64 px at first paint after reload) |
| All | Sidebar navigation (8 items, 3 sections) | Navigates; active item gets `aria-current` and the orange indicator | None | Implemented | Passed |
| All | Mobile drawer (below 1024 px) | "Open navigation" button opens it (the desktop rail is not shown); closes on Escape, backdrop click, link click and resize to desktop; locks page scroll | None | Implemented | Passed |
| All | Back button | Returns to the previous in-app page; on a document opened directly it goes to Documents with the last used filters | None | Implemented | Passed |
| All | Breadcrumbs | Section / page / document name; the Documents crumb keeps the last filters | `GET /documents/{id}` (name) | Implemented | Passed |
| All | Notifications button and panel | Unread count from real completed, review and failed job events; Escape closes | `GET /history?event=…` | Partially Implemented: no notification backend, so events come from processing history and read state is stored per browser | Passed |
| All | Notifications: Mark all as read | Clears the badge | None (browser storage) | Implemented | Passed |
| All | Notifications: Mark as read (one row) | Marks one event read | None (browser storage) | Implemented | Not Tested |
| All | Notifications: View document / View all activity | Opens the document or Processing History | None | Implemented | Not Tested |
| All | Workspace menu | Shows live readiness of database, broker and storage; Check status again | `GET /ready` | Implemented | Passed |
| All | Workspace menu: User guide | Opens `/guide` | None | Implemented | Passed |
| All | Workspace menu: API reference | Opens the API's Swagger page in a new tab | `GET /docs` | Implemented | Not Tested (URL returned 200 by curl) |
| All | Sign-in, profile, account settings, sign out | | Auth not in scope (CLAUDE.md) | Not Supported: menu states "Sign-in is not configured" | n/a |
| All | Toasts | Shown only after a confirmed success or a real error; dismiss button; auto-dismiss | Calling action | Implemented | Passed (save and verification toasts seen in the run) |
| All | Skip to content link | Moves focus to main content | None | Implemented | Not Tested |
| All | First-load screen | Brand mark, "Cottage Document Intelligence", spinner and "Loading workspace…"; shown only if the app has not started after 400 ms, faded out once it hydrates; never on in-app navigation | None | Implemented | Passed (hidden on a normal load; visible then gone with script loading slowed by 1.8 s) |
| All | First-load failure | If the app has not started after 15 s, the spinner is replaced by an explanation and a Reload link that works without JavaScript | None | Implemented | Passed (script chunks blocked) |
| All | Route loading skeletons (`loading.tsx` per route) | Page-shaped placeholders in the main area while a route loads; sidebar and navbar stay mounted | None | Implemented | Passed for Documents (same sidebar element before and after); other routes Not Tested |
| All | Route error boundary (`app/error.tsx`) | A page that fails to render shows a message and Try again in the main area | None | Implemented | Not Tested |
| All | Browser tab title and icon | "Page \| Cottage Document Intelligence"; Document Details uses the file name; navy and orange SVG app icon replaces the default Next.js favicon | `GET /documents/{id}` (file name) | Implemented | Passed (Overview, Document Details, icon served as SVG) |

## Overview

| Page | Component | Expected Behavior | Backend Dependency | Implementation Status | Test Result |
|---|---|---|---|---|---|
| Overview | KPI cards (6) | Values equal the API figures; tinted icon per metric (blue, blue, orange, amber, green, red); values always in the text colour; Failed Jobs icon is neutral when the count is 0 | `GET /stats` | Implemented | Passed |
| Overview | KPI layout | Six in one row when the content is at least 960 px wide, three from 608 px, two from 336 px, else one; follows the content width (container queries), so it changes with the sidebar | None | Implemented | Passed (6 at 1920/1440/1280, 3 at 1024/768, 2 at 390, both sidebar states) |
| Overview | KPI links | Documents, Invoices (search), Needing Review, Active Jobs, Failed Jobs open filtered pages; Pages Processed is not a link (no page list to filter) | None | Implemented | Passed (Needing Review, Failed Jobs) |
| Overview | Refresh | Re-requests stats and jobs; shows "Refreshing…" with a spinner, disabled and `aria-busy`, same width; the figures stay on screen | `GET /stats`, `GET /jobs` | Implemented | Passed |
| Overview | Upload Documents button | Opens Upload | None | Implemented | Not Tested |
| Overview | Document status donut | Five statuses in fixed colours; share = count ÷ `documents_total`; total in the centre; legend rows with count and share open the filtered Documents list; hover tooltip; empty state at 0 documents | `GET /stats` | Implemented | Passed (legend and segment count compared with `/stats`; tooltip "Completed: 2 (50%)"); empty state Not Tested |
| Overview | Pages by extraction method column chart | One column per method the API returns (no invented categories); value above each bar; axis with round steps; hover tooltip; screen-reader table | `GET /stats` | Implemented | Passed (8/3/1 compared with `/stats`; bar heights proportional; widens after sidebar collapse) |
| Overview | LLM usage and search | Six totals in a two-column grid | `GET /stats` | Implemented | Passed (all six compared with `/stats`) |
| Overview | Validation findings by rule | Rule, severity icon and label, count, sorted by count; View Review opens Review. Rows are not links: the review list cannot be filtered by rule | `GET /stats` | Partially Implemented: no rule filter in the API | Passed (row count, View Review) |
| Overview | Recent processing jobs | File-type icon, status badge, backend stage with the real percentage while running ("Waiting in queue", "Finished", "Stopped at …" otherwise), updated time; rows open the document; View All Jobs opens the queue | `GET /jobs` | Implemented | Passed (stage text, View All Jobs) |
| Overview | Loading and errors | Skeleton shaped like the dashboard on first load; error with Try again if `/stats` fails, recovering on retry | `GET /stats` | Implemented | Passed (slowed and failed `/stats`) |
| Overview | Date range filter, trends over time | | No time-series stats endpoint | Not Supported | n/a |

## Documents

| Page | Component | Expected Behavior | Backend Dependency | Implementation Status | Test Result |
|---|---|---|---|---|---|
| Documents | Search by file name | Debounced into the URL and the request; Clear search empties it | `GET /documents?q=` | Implemented | Passed |
| Documents | Status and File type filters | Filter the list through URL parameters | `GET /documents?status=&file_type=` | Implemented | Passed |
| Documents | Reset filters | Clears all filters | None | Implemented | Passed |
| Documents | Refresh, Upload | Reload list; open Upload | `GET /documents` | Implemented | Not Tested |
| Documents | Row click | Opens Document Details | None | Implemented | Not Tested (menu path tested) |
| Documents | Row menu: View details | Opens Document Details | None | Implemented | Passed |
| Documents | Row menu: Download original | Saves the stored file (same bytes) | `GET /documents/{id}/file` | Implemented | Passed (15,906 bytes, identical) |
| Documents | Row menu: Preview in new tab, Cross-verify | Opens the file; opens verification with the document preselected | `GET /documents/{id}/file` | Implemented | Not Tested |
| Documents | Row menu: Retry processing | Reprocesses; asks for confirmation when corrections exist or the status needs force | `POST /documents/{id}/reprocess` | Implemented | Not Tested (redesign); reprocess from detail passed in the earlier wrap-up run |
| Documents | Pagination | First, previous, next, last; "Showing x–y of n" | `page`, `page_size` | Implemented | Not Tested (fewer rows than one page) |
| Documents | Column sorting | | No sort parameter in the API | Not Supported: not shown | n/a |
| Documents | Delete, bulk actions | | No delete endpoint | Not Supported: not shown | n/a |
| Documents | Document type filter | | No classification field | Not Supported: not shown | n/a |

## Upload Documents

| Page | Component | Expected Behavior | Backend Dependency | Implementation Status | Test Result |
|---|---|---|---|---|---|
| Upload | Drop zone and Browse Files | Adds files to the selection | None | Implemented | Passed (unit and browser) |
| Upload | File checks | Unsupported types marked and never sent; files over the default size warned; same file twice skipped with a notice | None (client) | Implemented | Passed |
| Upload | Remove file, Clear all | Edit the selection | None | Implemented | Passed |
| Upload | Upload N files | Sends valid files with real upload progress; then polls each document's status | `POST /documents`, `GET /documents/{id}/status` | Implemented | Passed (3 synthetic files; unit tests) |
| Upload | Retry upload | After a network error the selection is kept and the button offers a retry | `POST /documents` | Implemented | Passed (unit test) |
| Upload | Server rejections | Per-file reasons from `UPLOAD_REJECTED` | `POST /documents` | Implemented | Passed (unit test) |
| Upload | Size and count limits | Shown as defaults (100 MB, 20 files) | `MAX_UPLOAD_MB`, `MAX_FILES_PER_UPLOAD` are not exposed by the API | Partially Implemented: the UI cannot read the configured values; the server still enforces them | Not Tested |
| Upload | Cancel an upload in flight | | No cancel endpoint | Not Supported | n/a |

## Processing Queue

| Page | Component | Expected Behavior | Backend Dependency | Implementation Status | Test Result |
|---|---|---|---|---|---|
| Queue | Job table with live refresh | Polls every 2 s while jobs run | `GET /jobs` | Implemented | Passed |
| Queue | Status filter, Reset, Refresh | Filters through the URL | `GET /jobs?status=` | Implemented | Passed (filter) |
| Queue | Show details | Job ID, attempts, times, LLM counts, heartbeat, error | `GET /jobs` | Implemented | Passed |
| Queue | Row menu: View document, Download, Retry processing | As on Documents | As above | Implemented | Not Tested |
| Queue | Progress bars | Real progress only; queued jobs say "Waiting in queue" | `GET /jobs` | Implemented | Passed (rendered) |
| Queue | Cancel job, text search | | No endpoints | Not Supported | n/a |

## Document Details

| Page | Component | Expected Behavior | Backend Dependency | Implementation Status | Test Result |
|---|---|---|---|---|---|
| Details | Tabs (Extracted Data, Extracted Tables, Validation, Processing Details, History) | Switch content; tab kept in the URL; arrow keys move between tabs | `GET /documents/{id}`, `/documents/{id}/invoices`, `/documents/{id}/history` | Implemented | Passed |
| Details | Viewer: previous and next page, page number | Moves the PDF viewer | `GET /documents/{id}/file` | Implemented | Passed (frame URL checked) |
| Details | Viewer: zoom in and out, Fit to width, Fit to page, Reset zoom | Changes the browser PDF viewer through URL fragments | As above | Partially Implemented: uses the browser's built-in viewer, so results depend on the browser; the visual effect was not checked headless | Passed (frame URL only) |
| Details | Viewer: Full screen | Puts the viewer in full screen | Fullscreen API | Implemented | Not Tested |
| Details | Viewer: Open original, Download | New tab; saves file | `GET /documents/{id}/file` | Implemented | Not Tested on this page (download passed on Documents) |
| Details | Viewer for TIFF and spreadsheets | Shows extracted page text instead | `GET /documents/{id}/pages/{n}` | Implemented | Not Tested |
| Details | Source page buttons (p. N) | Move the viewer to the cited page | None | Implemented | Passed |
| Details | Expand or collapse invoices; Review and correct | Toggle cards; open the invoice in Review | None | Implemented | Not Tested |
| Details | Refresh, Cross-verify, Retry processing | Reload; open verification; reprocess with confirmation | `POST /documents/{id}/reprocess` | Implemented | Not Tested |
| Details | History pagination | Pages through document history | `GET /documents/{id}/history` | Implemented | Not Tested |

## Validation & Review

| Page | Component | Expected Behavior | Backend Dependency | Implementation Status | Test Result |
|---|---|---|---|---|---|
| Review | Review status filter, invoice number and supplier search, Reset, Refresh | Filter the invoice queue | `GET /search/invoices` | Implemented | Not Tested |
| Review | Select invoice | Loads the editor | `GET /invoices/{id}`, `/invoices/{id}/corrections` | Implemented | Passed |
| Review | Edit fields and line items; unsaved-change count | Inline validation before save | None (client) | Implemented | Passed (browser and unit tests) |
| Review | Cancel changes | Discards edits | None | Implemented | Passed |
| Review | Save and revalidate | Sends only changed fields; new version and findings from the server; toast | `PATCH /invoices/{id}` | Implemented | Passed (real save and revert on a synthetic invoice) |
| Review | Version conflict: Reload latest version | Shown when another edit won | `PATCH` 409 | Implemented | Passed (unit test) |
| Review | Show original | Opens the viewer at the invoice's page | `GET /documents/{id}/file` | Implemented | Passed |
| Review | Open document | Opens Document Details at the page | None | Implemented | Not Tested |
| Review | Mark review complete without editing, filter by rule or severity | | No endpoint; review clears when revalidation passes | Not Supported | n/a |

## Cross-Verification

| Page | Component | Expected Behavior | Backend Dependency | Implementation Status | Test Result |
|---|---|---|---|---|---|
| Verification | Primary and secondary document selects | Run is disabled until two different documents are chosen | `GET /documents` | Implemented | Passed |
| Verification | Run Verification | Starts a real run and shows its results; toast | `POST /verifications` | Implemented | Passed (2 matched, 1 review, 1 + 1 unmatched) |
| Verification | Swap, Reset, Refresh documents | Edit the form | None | Implemented | Not Tested |
| Verification | Outcome tiles and outcome filter, review-only toggle, Reset filters | Filter results | `GET /verifications/{id}/results` | Implemented | Not Tested |
| Verification | Show field comparison | Side-by-side values with Same or Different, plus score parts | As above | Implemented | Passed |
| Verification | Source links | Open the invoice in Review or the document at the page | None | Implemented | Not Tested |
| Verification | Earlier runs list, Refresh | Opens a previous run | `GET /verifications` | Implemented | Not Tested |

## Search

| Page | Component | Expected Behavior | Backend Dependency | Implementation Status | Test Result |
|---|---|---|---|---|---|
| Search | Tabs (Keyword, Invoice fields, Semantic) | Switch mode; kept in the URL | None | Implemented | Passed |
| Search | Keyword search (Enter or Search) | Pages with highlighted matches | `GET /search/text` | Implemented | Passed (6 pages for a synthetic supplier name) |
| Search | Clear search | Empties the query and the URL | None | Implemented | Passed (browser and unit test) |
| Search | Invoice field filters, Apply, Reset | Filtered invoice table | `GET /search/invoices` | Implemented | Passed |
| Search | Semantic search, result count, minimum score | Ranked passages with scores and page refs | `GET /search/semantic` | Implemented | Passed (10 passages) |
| Search | View document | Opens Document Details at the matching page | None | Implemented | Passed (unit test) |

## Processing History

| Page | Component | Expected Behavior | Backend Dependency | Implementation Status | Test Result |
|---|---|---|---|---|---|
| History | Event filter, Reset, Refresh | Filters through the URL | `GET /history?event=` | Implemented | Passed (filter) |
| History | Execution details and error log | Shown as plain text; failures open by default | `GET /history` | Implemented | Passed |
| History | Pagination | As on Documents | `page`, `page_size` | Implemented | Not Tested |
| History | Date range filter, export | | No parameters or endpoint | Not Supported | n/a |

## User Guide

| Page | Component | Expected Behavior | Backend Dependency | Implementation Status | Test Result |
|---|---|---|---|---|---|
| Guide | Workflow sections with links | Static help that links to each page | None | Implemented | Passed (page loads from the menu) |

## Loading and busy states on other pages

| Page | Component | Expected Behavior | Backend Dependency | Implementation Status | Test Result |
|---|---|---|---|---|---|
| Documents, Queue, History | Table skeleton rows | Header, filter row and table placeholders on first load | List endpoints | Implemented | Passed (Documents); Queue, History Not Tested |
| Upload | Upload button | "Uploading…" with spinner, disabled and `aria-busy` until the server answers; a second click sends nothing | `POST /documents` | Implemented | Passed (unit test) |
| Upload, Queue, Details | Processing stage text | The backend's own stage names: Queued, Starting, Text extraction and OCR, AI invoice extraction, Validation, Search indexing, Done; real percentage, indeterminate bar only where none is reported | `GET /documents/{id}/status`, `GET /jobs` | Implemented | Passed (unit test for upload; Overview in browser) |
| Details | Preview and field placeholders | Page placeholder while the PDF frame loads; field skeletons while invoices load; "Preparing download…" on Download; "Retrying…" on Retry processing | `GET /documents/{id}`, `/invoices`, `/file` | Implemented | Not Tested (states too brief on the local stack to observe) |
| Review | Invoice editor and preview | Field and preview skeletons on first load; "Saving and validating…" on Save and revalidate | `GET /invoices/{id}`, `PATCH /invoices/{id}` | Implemented | Not Tested |
| Verification | Run Verification and refresh buttons | "Verifying…" while the run executes; "Refreshing…" on refresh | `POST /verifications` | Implemented | Not Tested |
| Search | Search and Apply filters buttons, results | "Searching…" on the button; result skeleton while the first response is pending | `GET /search/*` | Implemented | Passed (keyword search) |
| Documents, Queue, Details | Reprocess confirmation dialog | "Reprocessing…" on the confirm button | `POST /documents/{id}/reprocess` | Implemented | Not Tested |

## Checks across pages

| Check | Result |
|---|---|
| No horizontal page scroll at 1920, 1440, 1280, 1024, 768 and 390 px on Overview, Documents, Details, Review and Verification | Passed (30 page loads) |
| Overview at the same six widths with the sidebar expanded and collapsed: no horizontal scroll, navbar controls do not overlap | Passed (12 page loads) |
| Overview above the fold at 1440 × 900 | Passed: KPIs and all three chart panels visible (they end at 589 px) |
| Browser console errors during the run | 0 |
| HTTP responses ≥ 400 or failed requests during the run | 0 |
| Colours from tokens only (`grep` for hex values and `text-white`/`bg-white`/`text-black` outside `globals.css`) | 0 matches |
| WCAG AA contrast of the required palette | Mostly passes. Below 4.5:1: white on the primary orange `#BF5B0B` (4.45:1), orange text on white (4.45:1), muted `#64748B` on page background `#F5F7FA` (4.43:1). Input border `#CBD5E1` on white is 1.48:1 (3:1 is the target for control boundaries). These colours were specified for the redesign and were kept |
| Screen reader, keyboard-only walk-through, Firefox and Safari | Not Tested |
