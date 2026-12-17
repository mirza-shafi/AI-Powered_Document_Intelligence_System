# Test results

Raw output of commands run during Phases 1 to 5 and the final wrap-up on 2026-12-14, and the frontend redesign, UI refinement and audit fixes on 2026-12-17 (macOS arm64 host, Docker Desktop Linux arm64 VM). The newest phase comes first; earlier records follow unchanged. Output is pasted as captured; ANSI colour codes were stripped, and long outputs are trimmed where marked. Mocked (`unit`) and real-service (`e2e`) results are reported separately.

## Audit fixes (2026-12-17)

Checks after fixing the findings of the code audit (ADR-059 to ADR-068). macOS arm64 host, Node 25.2.0, Docker Desktop. Images rebuilt (`docker compose build migrate frontend`, `docker compose --profile test build tests`); the local database was migrated with `docker compose run --rm --no-deps migrate`, then backend, worker and frontend were recreated with `docker compose up -d --no-deps backend worker frontend`.

### Summary

| Check | Result |
|---|---|
| `docker compose run --rm --no-deps migrate` | `Running upgrade 0002 -> 0003`, `Running upgrade 0003 -> 0004` |
| `/ready` after the restart | `{"status":"ready","checks":{"database":"ok","pgvector":"ok","queue":"ok","storage":"ok"}}` |
| Backend `pytest -q -rs` in the rebuilt test image | 356 passed in 146.28s, 0 skipped (294 `unit`, 62 `e2e`, including the Groq e2e tests) |
| `ruff check .` and `ruff format --check .` (backend) | All checks passed; 111 files already formatted |
| `pytest -q scripts/tests` (scripts mounted) | 15 passed in 6.72s; `ruff` on `scripts`: all checks passed, 10 files already formatted |
| Frontend `npm run lint` / `typecheck` / `check:api` | exit 0 / exit 0 / `API types up to date` |
| Frontend `npm test` | 21 passed in 3 files |
| Frontend `npm run build` | exit 0, 13 static pages |
| `npm audit --omit=dev` | found 0 vulnerabilities |
| `scripts/ui_interaction_check.js` (`REUSE=1`) | 25 passed, 0 failed, 0 console errors, 0 failed requests |
| `scripts/ui_refinement_check.js` | 40 passed, 0 failed; failed requests 25, forced on purpose 15, unexpected 0 |
| Live upload of `datasets/generated/digital_modern.pdf` through the worker | reached `requires_review` with `uncertain fields: line_items, subtotal, total` (see below), then `completed` with 0 findings after the fix and a reprocess |

New tests were checked against the code before each fix where that was possible: the middleware tests (3 failed on the old code), the optimal-matching test (failed with greedy matching) and the EXIF test (failed without `exif_transpose`). A first EXIF test that OCRed a sideways photo passed with and without the fix, so it was replaced by one that checks the orientation of the image OCR receives.

### Regression found in the live run

The model returned amounts with thousands separators although the prompt asks for plain decimals:

```
"1,807.04"|"2,168.45"|{"page": 1, "amount": "66.96", "quantity": "3", "unit_price": "22.32", "description": "A4 paper box"}|...
```

The first version of the strict amount parsing (ADR-060) marked every such value uncertain, which would have sent every invoice over 999 to review. It now marks a grouped value uncertain only when the reading is ambiguous (`1,250`) or fails (commit `50e8282`). After rebuilding and reprocessing the same document:

```
completed done
0 []
```

The labelled evaluation (`scripts/evaluate.py`) and the 1,000-page benchmark were **not** re-run after these fixes; the numbers in `evaluation_report.md` are from 2026-12-14.

### Backend

```
........................................................................ [ 80%]
....................................................................     [100%]
356 passed in 146.28s (0:02:26)
294/356 tests collected (62 deselected) in 5.55s
62/356 tests collected (294 deselected) in 6.90s
```

### Frontend

```
 Test Files  3 passed (3)
      Tests  21 passed (21)
✓ Compiled successfully in 2.1s
✓ Generating static pages using 7 workers (13/13) in 701ms
found 0 vulnerabilities
```

### Browser checks

```
25 passed, 0 failed

CONSOLE ERRORS: 0
HTTP >=400 / FAILED REQUESTS: 0
```

```
40 passed, 0 failed
HTTP >=400 / failed requests: 25 (forced on purpose: 15); unexpected: 0
```

Data written by these checks: one synthetic upload (`digital_modern.pdf`) and its reprocess, one verification run, and one save-and-revert correction on synthetic invoice NW/26/6026 (interaction check).

## UI refinement (2026-12-17)

Checks after the compact overview, icon-rail sidebar and loading-state changes. macOS arm64 host, Node 25.2.0, Docker Desktop. Only the frontend changed, so backend tests were not rerun. The frontend image was rebuilt and only its container recreated (`docker compose build frontend && docker compose up -d --no-deps frontend`).

### Summary

| Check | Result |
|---|---|
| `npm run lint` | exit 0, no problems |
| `npm run typecheck` | exit 0 |
| `npm test` | 16 passed in 3 files (one new upload busy-state test) |
| `npm run build` | exit 0, 13 static pages |
| `scripts/ui_refinement_check.js` | 40 passed, 0 failed. Its 1 console error is the 503 it forced on `/stats`; its failed requests were forced (14) or cancelled by the browser on navigation (`net::ERR_ABORTED`); unexpected: 0 |
| `scripts/ui_interaction_check.js` (rerun, `REUSE=1`) | 25 passed, 0 failed, 0 console errors, 0 failed requests |
| `grep` for hex colours and `text-white`/`bg-white`/`text-black`/`bg-black` in `frontend/src` (`.ts`, `.tsx`, excluding the generated API types) | 0 matches |

### Unit tests

```
 RUN  v4.1.12 <repo>/frontend
 Test Files  3 passed (3)
      Tests  16 passed (16)
```

### Build routes

```
Route (app)
┌ ○ /
├ ○ /_not-found
├ ○ /documents
├   /documents/[id]
│ └ ◐ /documents/[id]
├ ○ /guide
├ ○ /history
├ ○ /icon.svg
├ ○ /queue
├ ○ /review
├ ○ /search
├ ○ /upload
└ ○ /verification


○  (Static)             prerendered as static content
◐  (Partial Prerender)  prerendered as static HTML with dynamic server-streamed content
```

### `scripts/ui_refinement_check.js`

```
PASS  Title and favicon  -- Overview | Cottage Document Intelligence; /icon.svg
PASS  Loader hidden after hydration on a normal load
PASS  Six KPI cards in one row at 1440 (sidebar expanded) with API values  -- values match /stats; card height 114px; Pages card is <div>
PASS  Failed Jobs value not red when zero  -- failed_jobs=0, icon class: bg-table-header
PASS  Donut legend counts and shares use the document total  -- Queued 0 0% | Processing 0 0% | Completed 2 50% | Needs review 2 50% | Failed 0 0%
PASS  Donut hover tooltip  -- Completed: 2 (50%)
PASS  Extraction method columns match the API  -- Digital text=8, OCR=3, Spreadsheet=1; heights 143,54,18; tooltip "Digital text: 8 pages (67%)"
PASS  LLM usage panel shows all six API metrics  -- panel height 295px
PASS  Findings rows match the API
PASS  Above the fold at 1440x900: charts fully visible, jobs panel starts  -- charts end at 589px, jobs start at 605px
PASS  Sidebar transition spec  -- width 0.28s cubic-bezier(0.4, 0, 0.2, 1)
PASS  Collapse to 64px rail; icons stay, labels fade, no overflow  -- mid 130px -> 64px, icon x fixed at 23px, centre 32
PASS  Content and charts widen after collapse  -- KPI 177->208px, bar plot 297->358px
PASS  Rail tooltip on hover and on keyboard focus  -- accessible text still "Search"
PASS  Rail navigation keeps state across routes and marks active
PASS  Collapsed preference survives reload without flashing open  -- first paint 64px, after load 64px
PASS  Expand restores 248px
PASS  Overview 1920px sidebar open: no horizontal overflow, KPI columns  -- 6 KPI columns
PASS  Overview 1440px sidebar open: no horizontal overflow, KPI columns  -- 6 KPI columns
PASS  Overview 1280px sidebar open: no horizontal overflow, KPI columns  -- 6 KPI columns
PASS  Overview 1024px sidebar open: no horizontal overflow, KPI columns  -- 3 KPI columns
PASS  Overview 768px sidebar open: no horizontal overflow, KPI columns  -- 3 KPI columns
PASS  Overview 390px sidebar open: no horizontal overflow, KPI columns  -- 2 KPI columns
PASS  Overview 1920px sidebar closed: no horizontal overflow, KPI columns  -- 6 KPI columns
PASS  Overview 1440px sidebar closed: no horizontal overflow, KPI columns  -- 6 KPI columns
PASS  Overview 1280px sidebar closed: no horizontal overflow, KPI columns  -- 6 KPI columns
PASS  Overview 1024px sidebar closed: no horizontal overflow, KPI columns  -- 3 KPI columns
PASS  Overview 768px sidebar closed: no horizontal overflow, KPI columns  -- 3 KPI columns
PASS  Overview 390px sidebar closed: no horizontal overflow, KPI columns  -- 2 KPI columns
PASS  Mobile 390: no rail, drawer opens and closes on navigation
PASS  Dashboard skeleton while /stats is pending, then data  -- 79 skeleton blocks shown
PASS  Refresh button: Refreshing…, disabled, aria-busy, same width, data kept  -- width 131.03125px before and during
PASS  Error state with retry when /stats fails, recovery on retry
PASS  Route loading skeleton during slow navigation keeps the shell  -- table skeleton shown, same sidebar element
PASS  Search button: Searching… and result skeleton while pending
PASS  Document details: tab title is the file name, preview placeholder  -- vendor_copy_a.pdf | Cottage Document Intelligence
PASS  Processing indicators use backend stages  -- Finished
PASS  View All Jobs and View Review buttons navigate
PASS  Slow start: loader appears after 400ms and fades once hydrated  -- during: "Cottage Document Intelligence Loading workspace…"
PASS  Failed start: loader switches to a reload message  -- The workspace did not finish loading. Check that the application is running, then reload the page. Reload

40 passed, 0 failed
console errors: 1
  http://localhost:3000/ :: Failed to load resource: the server responded with a status of 503 (Service Unavailable)
requests cancelled by navigation (net::ERR_ABORTED): 23
HTTP >=400 / failed requests: 24 (forced on purpose: 14); unexpected: 0
```

### `scripts/ui_interaction_check.js` (rerun)

```
PASS | Overview: KPI values match /api/v1/stats | Total Documents=4, Pages Processed=12, Total Invoices=13, Invoices Needing Review=2, Active Jobs=0, Failed Jobs=0
PASS | Overview: Refresh re-requests /stats | 
PASS | Overview: KPI 'Invoices Needing Review' opens /review | 
PASS | Sidebar: collapses to a 64px icon rail, main grows, links stay usable, state persists | main 1192 -> 1376px
PASS | Sidebar: every nav item navigates and gets aria-current + breadcrumb | 8 routes
PASS | Notifications: opens, lists real events, Escape closes, mark-all clears badge | Notifications, 4 unread -> Notifications; 4 rows
PASS | Workspace menu: shows live readiness; opening it closes notifications | 
PASS | Workspace menu: User guide link navigates | 
PASS | Upload: invalid type flagged and skipped, duplicate skipped, remove + clear all work | 
PASS | Upload: real upload of 3 synthetic files, live status reaches a final state | REUSED documents uploaded in the first run (no new upload)
PASS | Queue: rows render, details expand, status filter changes URL and request | 
PASS | Documents: search debounces into URL + request; clear and reset work | 2 rows for "april"
PASS | Documents: row menu -> View details; Back returns to filtered list | 
PASS | Documents: Download original saves the real file | 15906 bytes
PASS | Details: tabs switch, viewer page/zoom controls drive the PDF frame | 
PASS | Details: source-page button moves the viewer | clicked "p. 1"
PASS | Review: select invoice, edit + cancel, save a correction and see server revalidation | invoice NW/26/6026 customer edited and reverted
PASS | Review: Show original opens the viewer at the invoice page | 
PASS | Verification: Run disabled until two docs chosen; real run completes with results | {"matched":2,"needs_review":1,"unmatched_left":1,"unmatched_right":1}
PASS | Search: keyword via Enter shows highlighted hits; clear empties | 6 matching pages
PASS | Search: semantic mode returns scored passages | 10 passages, ranked by cosine similarity (sentence-transformers/all-MiniLM-L6-v2)
PASS | Search: invoice filters apply and reset | 
PASS | History: event filter, details expand | 
PASS | Mobile 390px: drawer opens, Escape + backdrop + link close it, scroll lock, no overflow | scroll lock while open: body overflow hidden
PASS | Responsive: no horizontal page overflow at 6 widths on 5 pages | 30 page loads

25 passed, 0 failed

CONSOLE ERRORS: 0
HTTP >=400 / FAILED REQUESTS: 0
```

### Not checked

Screen reader and keyboard-only walk-through beyond the rail tooltip, Firefox and Safari, the route error boundary, page skeletons other than Overview, Documents and Search results, and the brief busy labels on Details, Review and Verification (too fast on the local stack to observe). Screenshots of both sidebar states were taken but are not committed (they show document names from the local database).

## Frontend redesign (2026-12-17)

Checks after the Cottage navy and orange redesign. macOS arm64 host, Node 25.2.0, Docker Desktop. Only the frontend changed. Output pasted as captured; long output trimmed where marked.

### Summary

| Check | Result |
|---|---|
| `npm run lint` | no problems reported |
| `npm run typecheck` | passes |
| `npm test` | 3 files, 15 passed (12 before, plus 3 new: unsupported and duplicate files, network retry, clear search) |
| `npm run build` | 13 static pages; `/documents/[id]` partial prerender |
| `docker compose build frontend && docker compose up -d --no-deps frontend` | built and started |
| `scripts/ui_interaction_check.js` against the live stack | 25 passed, 0 failed; 0 console errors; 0 HTTP responses ≥ 400 or failed requests |
| Hex colours or `text-white`/`bg-white`/`text-black` outside `globals.css` | 0 matches |
| Backend tests | not re-run (no backend change) |

Earlier runs of the browser check during the redesign: first run 18 of 25 (5 script mistakes and 1 real bug, the 43 px overflow at 390 px, fixed); second run 24 of 25 (tab state lagged the URL, fixed with ADR-054).

### Unit tests

```
 Test Files  3 passed (3)
      Tests  15 passed (15)
   Duration  4.28s (transform 731ms, setup 735ms, import 3.50s, tests 3.29s, environment 2.25s)
```

### Build (trimmed to the route table)

```
✓ Generating static pages using 7 workers (13/13) in 516ms
Route (app)
┌ ○ /
├ ○ /_not-found
├ ○ /documents
├   /documents/[id]
│ └ ◐ /documents/[id]
├ ○ /guide
├ ○ /history
├ ○ /queue
├ ○ /review
├ ○ /search
├ ○ /upload
└ ○ /verification
```

### Browser interaction check

`REUSE=1 node scripts/ui_interaction_check.js datasets/generated` (Playwright from a scratch folder via `NODE_PATH`, cached Chromium via `CHROME_PATH`). `REUSE=1` reused the three synthetic documents uploaded by the first run of the same session.

```
PASS | Overview: KPI values match /api/v1/stats | Total Documents=4, Pages Processed=12, Total Invoices=13, Invoices Needing Review=2, Active Jobs=0, Failed Jobs=0
PASS | Overview: Refresh re-requests /stats |
PASS | Overview: KPI 'Invoices Needing Review' opens /review |
PASS | Sidebar: collapse animates to 0 width, main grows, state persists after reload | main 1192 -> 1440px
PASS | Sidebar: every nav item navigates and gets aria-current + breadcrumb | 8 routes
PASS | Notifications: opens, lists real events, Escape closes, mark-all clears badge | Notifications, 4 unread -> Notifications; 4 rows
PASS | Workspace menu: shows live readiness; opening it closes notifications |
PASS | Workspace menu: User guide link navigates |
PASS | Upload: invalid type flagged and skipped, duplicate skipped, remove + clear all work |
PASS | Upload: real upload of 3 synthetic files, live status reaches a final state | REUSED documents uploaded in the first run (no new upload)
PASS | Queue: rows render, details expand, status filter changes URL and request |
PASS | Documents: search debounces into URL + request; clear and reset work | 2 rows for "april"
PASS | Documents: row menu -> View details; Back returns to filtered list |
PASS | Documents: Download original saves the real file | 15906 bytes
PASS | Details: tabs switch, viewer page/zoom controls drive the PDF frame |
PASS | Details: source-page button moves the viewer | clicked "p. 1"
PASS | Review: select invoice, edit + cancel, save a correction and see server revalidation | invoice NW/26/6026 customer edited and reverted
PASS | Review: Show original opens the viewer at the invoice page |
PASS | Verification: Run disabled until two docs chosen; real run completes with results | {"matched":2,"needs_review":1,"unmatched_left":1,"unmatched_right":1}
PASS | Search: keyword via Enter shows highlighted hits; clear empties | 6 matching pages
PASS | Search: semantic mode returns scored passages | 10 passages, ranked by cosine similarity (sentence-transformers/all-MiniLM-L6-v2)
PASS | Search: invoice filters apply and reset |
PASS | History: event filter, details expand |
PASS | Mobile 390px: drawer opens, Escape + backdrop + link close it, scroll lock, no overflow | scroll lock while open: body overflow hidden
PASS | Responsive: no horizontal page overflow at 6 widths on 5 pages | 30 page loads

25 passed, 0 failed

CONSOLE ERRORS: 0
HTTP >=400 / FAILED REQUESTS: 0
```

The committed copy of the script was run once more the same way: 25 passed, 0 failed, 0 console errors, 0 failed requests.

### Data left by these checks

Synthetic only: three uploaded documents (`vendor_copy_a.pdf`, `april_batch.pdf`, `april_ledger.csv`), the verification runs started by each browser-check run, and correction-history entries on invoice NW/26/6026 (each run saves a customer-name change and reverts it). The API has no delete endpoint, so they remain in the local database.

### Not checked

Rendered PDF pages and the visual zoom in the browser viewer (only the frame URL), Full screen, pagination past one page, screen readers, keyboard-only use, Firefox and Safari.

## Final wrap-up (2026-12-14)

Checks for the final audit. Same host and Docker VM unless stated. All commands below ran in this session; output is pasted as captured and trimmed where marked. The Groq key was never printed.

### Wrap-up summary

| Check | Result |
|---|---|
| `docker compose --profile test run --rm tests pytest -v` (README command, rebuilt dev image) | 294 passed in 222.73s (0 skipped; includes the Groq e2e tests) |
| `pytest -q scripts/tests` (README command) | 15 passed in 14.18s |
| `ruff check` and `ruff format --check` over `app tests migrations scripts` | All checks passed; 121 files already formatted |
| Frontend commands from the README in a fresh `git clone` (`npm ci`, lint, typecheck, `check:api`, build, `npm test`) | exit 0; 0 vulnerabilities; `API types up to date`; 12 passed |
| Frontend after the layout fix (host) | lint and typecheck pass; 12 passed |
| Headless Chromium against the live stack | 21 of 25 checks passed on the first run; the 4 failures were 3 script mistakes and 1 real layout bug, fixed in `ad4d218`; re-checks below all pass |
| Linux amd64: `docker buildx build --platform linux/amd64 --target dev` | exit 0, image `linux/amd64` |
| Linux amd64: `pytest -m unit` in that image (QEMU emulation) | 240 passed, 53 deselected in 137.52s |
| README API demo, health, ready, migrate commands | outputs match the README |
| Dataset regeneration with the default seed | ground truth, CSV and images byte-identical; 21 readable PDFs same text and same rendered pages; XLSX same cells |
| README benchmark command, 40-page smoke run, `--llm-units 0` | ran; LLM step reported `NOT RUN: --llm-units 0` |
| Secrets scan of all Git history for `gsk_` keys | 0 matches; only `.env.example` ever tracked |
| Data left by the wrap-up | 0 documents, verification runs, embeddings and jobs; no stored files |

New test: `tests/unit/test_app.py::test_logs_hold_no_query_body_headers_or_key` (SEC-06). Commit `2c30d40`.

### Headless browser check

A Node script (kept in the session scratchpad, not in the repo) drove Chromium 1234 through `playwright-core` 1.62.1 against `http://localhost:3000` with the API at `http://localhost:8000`. It uploaded 4 synthetic files from `datasets/generated/`: 2 by a simulated drag and drop and 2 through the file picker. The PDF and image invoices went through the normal pipeline, including Groq extraction; the request count for this run was not recorded. The documents and their stored files were deleted afterwards with `scripts/evaluate.py`'s `cleanup()`.

First run:

```
PASS  load /  — HTTP 200, h1="Dashboard"
PASS  load /documents  — HTTP 200, h1="Documents"
PASS  load /upload  — HTTP 200, h1="Upload"
PASS  load /queue  — HTTP 200, h1="Processing Queue"
PASS  load /review  — HTTP 200, h1="Validation and review"
PASS  load /verification  — HTTP 200, h1="Cross-verification"
PASS  load /search  — HTTP 200, h1="Search"
PASS  load /history  — HTTP 200, h1="Processing History"
PASS  drag-and-drop upload of 2 files
PASS  file-picker upload of 2 files
FAIL  upload page shows processing finish  — 602 s
statuses: april_ledger.csv=requires_review, april_batch.pdf=completed, image_classic.png=requires_review, digital_total_error.pdf=requires_review
FAIL  detail preview digital_total_error.pdf  — src fetch null
FAIL  detail preview image_classic.png  — src fetch null
PASS  reprocess from detail page  — status after: requires_review
PASS  review: list, original preview, edit + save  — 3 invoices listed; "Invoice NW/26/6411p. 1 · version 2"
PASS  verification run from UI  — 4
Matched
PASS  keyword search  — 6 results
PASS  semantic search  — 7 results
PASS  with data /  — 20 table rows
PASS  with data /documents  — 4 table rows
PASS  with data /queue  — 5 table rows
PASS  with data /history  — 50 table rows
PASS  mobile 390px /: no page-level horizontal scroll  — overflow 0px
PASS  mobile 390px /documents: no page-level horizontal scroll  — overflow 0px
FAIL  mobile 390px /review: no page-level horizontal scroll  — overflow 36px

console errors: none
API failures (>=400): [
  'failed http://localhost:8000/api/v1/documents/06a1d521-7431-4c82-9fe9-855bf1429c00/file net::ERR_ABORTED'
]
API calls seen: 164
history entries for reprocessed doc: 22

21/25 checks passed
```

What the failures were:

- **Processing finish:** a script mistake. Its text match also caught the "Processing" column header and the sidebar link. The screenshot at that point shows both files at "Completed" and "Needs review" with full progress bars.
- **Detail previews:** a script mistake. The preview is on the "Original" tab, and the script looked on the default tab. Re-check on `?tab=original`:

  ```
  digital_total_error.pdf | file response: 200 application/pdf | iframe: 1 | img loaded: null | panel:
  image_classic.png | file response: 200 image/png | iframe: 0 | img loaded: true | panel:
  april_ledger.csv | file response: none | iframe: 0 | img loaded: null | panel: Spreadsheets are not previewed inline; the extracted sheet text is under Pages. Open the original file.
  console errors: none
  ```

- **`ERR_ABORTED`:** the review page's original-file iframe was still loading when the script moved to the next page.
- **Review page at 390 px:** a real bug. A wider check over 10 views at three widths then found more:

  ```
  width 390: 10 pages, overflow: /review?scope=all&invoice=7c283d00-275d-49df-8033-620d34798713: 26px, console errors: 0
  width 768: 10 pages, overflow: /: 122px; /documents: 232px; /queue: 739px; /verification: 303px; /history: 572px; /documents/25cf7d1c-31ca-4b59-ac3b-da12eebf7815: 36px, console errors: 0
  width 1440: 10 pages, overflow: /queue: 67px, console errors: 0
  ```

  `<main>` and the line-items `<fieldset>` grew to the width of their widest table, so the table's own scroll container never took effect. The fix adds `min-w-0` to both and `grid-cols-1` to three grids (commit `ad4d218`). After rebuilding the frontend image:

  ```
  width 390: 10 pages, overflow: none, console errors: 0
  width 768: 10 pages, overflow: none, console errors: 0
  width 1440: 10 pages, overflow: none, console errors: 0
  ```

Not covered by the browser check: keyboard-only use, screen readers, browsers other than Chromium, pagination beyond the first page, and error states (covered by unit tests only).

### Linux amd64 (emulated)

```
$ docker buildx build --platform linux/amd64 --target dev -t docintel-backend:dev-amd64 --load backend
#21 DONE 122.4s
exit=0
$ docker image inspect docintel-backend:dev-amd64 --format '{{.Os}}/{{.Architecture}} {{.Size}}'
linux/amd64 628741849
$ docker run --rm --platform linux/amd64 --network none -e GROQ_API_KEY= docintel-backend:dev-amd64 python -m pytest -m unit -q -p no:cacheprovider
........................................................................ [ 30%]
........................................................................ [ 60%]
........................................................................ [ 90%]
........................                                                 [100%]
240 passed, 53 deselected in 137.52s (0:02:17)
```

This ran under QEMU emulation on the arm64 Mac, without network. e2e tests, the worker and the frontend were not run on amd64.

### README commands

```
$ curl -s http://localhost:8000/health
{"status":"ok"}
$ curl -s http://localhost:8000/ready
{"status":"ready","checks":{"database":"ok","pgvector":"ok","queue":"ok","storage":"ok"}}
$ docker compose run --rm --no-deps migrate alembic current
0002 (head)
$ curl -s -F "files=@demo.csv;type=text/csv" http://localhost:8000/api/v1/documents
{"items":[{"filename":"demo.csv","accepted":true,"document_id":"ca35948b-…","job_id":"e95f9219-…","status":"queued","duplicate_of_document_id":null,"error":null}],"accepted":1,"rejected":0}
$ curl -s http://localhost:8000/api/v1/documents/<document_id>/status      # trimmed
{"document_id":"ca35948b-…","status":"completed","progress_pct":100,"stage":"done", … "llm_requests":0, …}
$ curl -s http://localhost:8000/api/v1/documents/<document_id>/invoices    # trimmed
[{… "sheet_name":"csv","row_start":2,"row_end":2,"invoice_number":"DEMO-1","invoice_date":"2026-01-15","supplier_name":"Northwind Paper Co","customer_name":"Example Retail","subtotal":"100.0000","tax":"10.0000","total":"110.0000","currency":"USD" …
$ curl -s "http://localhost:8000/api/v1/search/semantic?q=office+paper+supplies&k=5"   # trimmed
{"query":"office paper supplies","model":"sentence-transformers/all-MiniLM-L6-v2","results":[{"document_id":"ca35948b-…","document_name":"demo.csv", …
```

The keyword and invoice-filter searches also returned the demo invoice. The demo document was deleted afterwards.

Fresh clone, frontend (trimmed to the result lines):

```
added 636 packages, and audited 637 packages in 44s
found 0 vulnerabilities
API types up to date
✓ Compiled successfully in 26.7s
 Test Files  3 passed (3)
      Tests  12 passed (12)
exit=0
```

Dataset regeneration: SHA-256 of all 55 files under `datasets/generated/` (including per-file ground truth) before and after re-running `generate_dataset.py`. The ground truth, CSV and image files matched. The PDFs and XLSX did not, so a second copy was generated and compared by content:

```
password_protected.pdf encrypted, page count 1 1
pdfs with same text and same rendered pages: 21 differ: 0
xlsx cells equal: True | created: 2026-12-14 12:57:58 2026-12-14 12:58:23
```

(MuPDF printed "object is not a stream" for the deliberately truncated PDF, which it then repaired.)

Benchmark command, 40-page smoke run:

```
benchmark: 40 pages, 28 invoices, 2 scanned pages, 0.3 MB -> /app/datasets/benchmark/large_40.pdf
 "llm": {
  "status": "NOT RUN: --llm-units 0"
 }
[13:00:04] results -> /tmp/b40.json
```

Not re-run in the wrap-up: the full evaluation (`scripts/evaluate.py`, 51 Groq requests) and the full 1,000-page benchmark. Their Phase 5 output is below.

## Phase 5 (2026-12-14)

Synthetic dataset, end-to-end evaluation and the 1,000-page benchmark. Same host and Docker VM. All commands below ran in this session; output is pasted as captured. The Groq key was never printed. Metrics and their meaning: `evaluation_report.md`; raw results: `docs/evaluation/`.

### Phase 5 summary

| Check | Result |
|---|---|
| `pytest -q` (all, rebuilt `docintel-backend:dev` image, no source mounts) | 293 passed in 90.63s (0:01:30) |
| `pytest -m unit` | 240 passed, 53 deselected |
| `pytest -m e2e` | 53 passed, 240 deselected |
| `pytest scripts/tests` (scoring formulas, generator determinism; scripts mounted) | 15 passed |
| `ruff check` and `ruff format --check` over `app tests migrations scripts` | All checks passed; 121 files already formatted |
| Frontend `npm run lint`, `typecheck`, `check:api`, `npm test` (host, Node 25.2.0; no frontend change this phase) | all passed; `API types up to date`; 12 passed |
| `docker compose --profile test build backend tests` + `up -d` | built; migrate exited 0 at revision 0002; all services healthy |
| Evaluation run (HTTP upload of 27 files, real worker, real Groq) | all 27 documents finished; results below |
| 1,000-page benchmark (disposable database, LLM off, then 15 Groq units) | 656.7 s, peak RSS 1,532 MB; 15 units at 4.63 per minute |

New tests this phase: `scripts/tests/test_evallib.py` (15), `test_truncated_pdf_is_reported_as_repaired` (unit), `test_repaired_pdf_is_sent_to_review_with_reason` and `test_reprocess_after_verification_keeps_results` (e2e).

### Bug found by the evaluation: reprocessing a verified document

The first evaluation run crashed in its own cleanup with `CheckViolation ... ck_verification_results_has_side`. The same constraint broke reprocessing. Reproduced first with a new e2e test, before any fix:

```
>       assert api.run(r.json()["id"], embedder=HashEmbedder()).status == "requires_review"
E       AssertionError: assert 'failed' == 'requires_review'
E         + failed
tests/e2e/test_search_verification.py:294: AssertionError
psycopg.errors.CheckViolation: new row for relation "verification_results" violates check constraint "ck_verification_results_has_side"
```

After migration 0002, `test_migration_cycle.py`, `test_search_verification.py` and `test_database.py` gave `1 failed, 22 passed`. The failure was `test_database_is_at_migration_head` (`assert '0001' == '0002'`): the main database was still at 0001. `alembic upgrade head` on it printed `Running upgrade 0001 -> 0002`. The next test-container start failed (`service "migrate" didn't complete successfully: exit 255`) because the old image did not know revision 0002; after rebuilding the images the full suite passed (293).

### Evaluation run

Upload and processing (first run; the scoring results were lost when its cleanup hit the bug above, so the same stored documents were then re-scored with `--rescore`, without new Groq calls):

```
[11:34:33] uploading 27 files
[11:34:37] 0/27 documents finished
[11:35:38] 6/27 documents finished
[11:36:38] 9/27 documents finished
[11:37:38] 13/27 documents finished
[11:38:41] 14/27 documents finished
[11:39:43] 18/27 documents finished
[11:40:46] 19/27 documents finished
[11:41:48] 21/27 documents finished
[11:42:49] 26/27 documents finished
[11:42:58] all documents finished in 505.2s
[SQL: DELETE FROM documents WHERE id = %(d)s]
[parameters: {'d': 'b257aead-f472-4781-9b29-8d2773194f4d'}]
```

Final re-score with cleanup:

```
[11:50:31] 27/27 documents finished
[11:50:34] all documents finished
[11:50:35] full results -> docs/evaluation/results.json
[11:50:36] cleanup: deleted 27 documents, 0 left
```

Database afterwards: `documents 0`, `verification_runs 0`, `document_embeddings 0`; no files under `storage/uploads`.

### Benchmark run

```
[11:52:51] benchmark database ready; processing large_1000.pdf
[11:53:11] models loaded in 18.7s (not part of the timed run)
[12:04:08] pipeline: 1000 pages in 656.67s, peak RSS 1532.2 MB
[12:04:08] boundaries: precision 0.989 recall 0.9945
[12:04:12] unit pages 1-1: 2.8s
[12:04:15] unit pages 2-2: 2.3s
[12:04:17] unit pages 3-3: 2.7s
[12:04:20] unit pages 4-5: 2.5s
[12:04:22] unit pages 6-6: 2.3s
[12:05:17] unit pages 7-9: 55.4s
[12:05:20] unit pages 10-10: 2.5s
[12:05:23] unit pages 11-11: 2.7s
[12:05:25] unit pages 12-12: 2.4s
[12:06:18] unit pages 13-14: 53.0s
[12:06:21] unit pages 15-16: 3.2s
[12:06:24] unit pages 17-18: 2.7s
[12:06:26] unit pages 19-19: 2.3s
[12:06:29] unit pages 20-21: 3.2s
[12:07:24] unit pages 22-22: 54.6s
[12:07:24] results -> docs/evaluation/benchmark_1000.json
```

## Phase 4 (2026-12-14)

Cross-verification, keyword and semantic search, and the nine UI pages. Same host and Docker VM. All commands below ran in this session; output is pasted as captured (ANSI colour codes stripped). The Groq key was never printed.

### Phase 4 summary

| Check | Result |
|---|---|
| `pytest -q` (all, rebuilt `docintel-backend:dev` image, no source mounts) | 290 passed in 94.46s (0:01:34) |
| `pytest -m unit` | 239 passed, 51 deselected |
| `pytest -m e2e` (real PostgreSQL, Valkey and MiniLM model; Groq for the Phase 2 extraction tests) | 51 passed, 239 deselected |
| New backend tests: `test_verification_matching.py`, `test_search_units.py`, `test_search_verification.py` | 40 passed |
| `ruff check .` and `ruff format --check .` (whole backend, migrations included for the first time) | All checks passed; 113 files already formatted |
| Frontend `npm run lint`, `typecheck`, `check:api`, `build` (host, Node 25.2.0) | all passed; `API types up to date`; 12 routes generated |
| Frontend `npm test` (Vitest, host Node 25.2.0) | 12 passed |
| Frontend tests in the image's `deps` stage (Node 22.21.1) | 12 passed |
| `docker compose build frontend` + `up -d`; all 9 routes over HTTP | built; every route 200 |
| Live run through the stack (HTTP upload, real worker, real Groq, real MiniLM) | PDF and CSV processed and indexed; verification, three searches; cleaned up |
| First semantic query after API restart, with background warm-up | 1.5 s (26 s before the change) |

What the tests do and do not cover. Backend e2e tests use the real database and pipeline code with a scripted LLM and, except one test, a hashed bag-of-words embedder; one test loads the real MiniLM model. Frontend tests run in jsdom with `fetch` stubbed: they check what the UI sends and renders, not the real API. The live run is the only end-to-end check through the browser-facing API with the real worker. No page was checked by hand in a browser.

### New backend tests (verbose)

```
tests/unit/test_verification_matching.py::test_default_settings_give_default_config PASSED
tests/unit/test_verification_matching.py::test_identical_invoices_match_with_full_score PASSED
tests/unit/test_verification_matching.py::test_score_components_and_weights PASSED
tests/unit/test_verification_matching.py::test_amount_difference_needs_review_with_discrepancy PASSED
tests/unit/test_verification_matching.py::test_number_typo_falls_below_review_threshold PASSED
tests/unit/test_verification_matching.py::test_currency_conflict_zeroes_total_component PASSED
tests/unit/test_verification_matching.py::test_missing_values_score_zero_and_are_listed PASSED
tests/unit/test_verification_matching.py::test_one_to_one_assignment_prefers_best_pair PASSED
tests/unit/test_verification_matching.py::test_one_right_invoice_cannot_match_twice PASSED
tests/unit/test_verification_matching.py::test_duplicates_within_a_side_are_reported_and_not_matched PASSED
tests/unit/test_verification_matching.py::test_threshold_reached_despite_float_weights PASSED
tests/unit/test_verification_matching.py::test_empty_sides PASSED
tests/unit/test_verification_matching.py::test_compare_fields_amounts_use_tolerance PASSED
tests/unit/test_verification_matching.py::test_large_sides_are_fast_enough PASSED
tests/unit/test_search_units.py::test_short_text_is_one_chunk_and_whitespace_collapsed PASSED
tests/unit/test_search_units.py::test_long_text_chunks_overlap_and_cover_everything PASSED
tests/unit/test_search_units.py::test_text_without_spaces_still_terminates PASSED
tests/unit/test_search_units.py::test_invalid_parameters[800-800] PASSED
tests/unit/test_search_units.py::test_invalid_parameters[800-900] PASSED
tests/unit/test_search_units.py::test_invalid_parameters[0-0] PASSED
tests/unit/test_search_units.py::test_invalid_parameters[100--1] PASSED
tests/unit/test_search_units.py::test_chunks_keep_page_numbers PASSED
tests/unit/test_search_units.py::test_chunk_settings_validated PASSED
tests/unit/test_search_units.py::test_split_headline_marks_highlights PASSED
tests/unit/test_search_units.py::test_embedder_warmup_runs_in_background_and_can_be_disabled PASSED
tests/unit/test_search_units.py::test_embedder_warmup_failure_is_logged_not_raised PASSED
tests/e2e/test_search_verification.py::test_pipeline_indexes_pages PASSED
tests/e2e/test_search_verification.py::test_reprocess_replaces_chunks PASSED
tests/e2e/test_search_verification.py::test_index_failure_does_not_fail_document PASSED
tests/e2e/test_search_verification.py::test_full_text_search_with_highlights PASSED
tests/e2e/test_search_verification.py::test_full_text_query_syntax_is_safe PASSED
tests/e2e/test_search_verification.py::test_invoice_filters PASSED
tests/e2e/test_search_verification.py::test_semantic_search_with_injected_embedder PASSED
tests/e2e/test_search_verification.py::test_semantic_search_disabled PASSED
tests/e2e/test_search_verification.py::test_real_embedding_model_finds_meaning_not_words PASSED
tests/e2e/test_search_verification.py::test_pdf_to_spreadsheet_verification PASSED
tests/e2e/test_search_verification.py::test_pdf_to_pdf_verification PASSED
tests/e2e/test_search_verification.py::test_verification_errors PASSED
tests/e2e/test_search_verification.py::test_verification_limit PASSED
tests/e2e/test_search_verification.py::test_global_history PASSED
============================= 40 passed in 27.48s ==============================
```

### Frontend tests (verbose, host)

```
 ✓ tests/search.test.tsx > search flow > submits a keyword query into the URL 356ms
 ✓ tests/search.test.tsx > search flow > renders keyword highlights as marks and never as HTML 45ms
 ✓ tests/search.test.tsx > search flow > shows semantic results with scores and page references 16ms
 ✓ tests/search.test.tsx > search flow > shows the server's message when semantic search is turned off 23ms
 ✓ tests/search.test.tsx > search flow > sends invoice filters and blocks an inverted date range 213ms
 ✓ tests/correction.test.tsx > correction flow > sends only changed fields with the loaded version and shows the revalidated result 562ms
 ✓ tests/correction.test.tsx > correction flow > edits, deletes and adds line items 252ms
 ✓ tests/correction.test.tsx > correction flow > blocks invalid amounts inline without calling the API 69ms
 ✓ tests/correction.test.tsx > correction flow > explains a version conflict and offers to reload the latest version 173ms
 ✓ tests/upload.test.tsx > upload flow > uploads selected files and follows real processing status until it finishes 1844ms
 ✓ tests/upload.test.tsx > upload flow > shows per-file reasons when the server rejects the upload 43ms
 ✓ tests/upload.test.tsx > upload flow > removes a selected file before upload 40ms
 Test Files  3 passed (3)
      Tests  12 passed (12)
```

### Frontend tests on Node 22.21.1 (image `deps` stage)

```
v22.21.1
 Test Files  3 passed (3)
      Tests  12 passed (12)
   Start at  09:45:24
   Duration  17.04s (transform 11.05s, setup 5.53s, import 16.42s, tests 13.22s, environment 9.74s)
```

### Frontend routes from the rebuilt container

The document id is a random UUID; the page shell returns 200 and the view then shows "not found" from the API.

```
200 /
200 /documents
200 /documents/00000000-0000-4000-8000-000000000000
200 /upload
200 /queue
200 /review
200 /verification
200 /search
200 /history
```

### Live run through the running stack

Script: upload a synthetic one-invoice PDF and a two-row CSV ledger (one row matches the PDF, one does not), wait for the worker, then call verification and the three searches over HTTP, then delete the two documents (runs, chunks and invoices cascade) and their files. The last line was run separately after restarting the API with the warm-up change.

```
upload 201 {'accepted': 2, 'rejected': 0}
doc=pdf status=completed progress=100 llm_requests=1 tokens_in=1203 tokens_out=834
   index events [('stage_started', 'index', None), ('stage_completed', 'index', {'model': 'sentence-transformers/all-MiniLM-L6-v2', 'pages': 1, 'chunks': 1})]
doc=csv status=completed progress=100 llm_requests=0 tokens_in=0 tokens_out=0
   index events [('stage_started', 'index', None), ('stage_completed', 'index', {'model': 'sentence-transformers/all-MiniLM-L6-v2', 'pages': 1, 'chunks': 1})]
processing seconds=36.5
stats embedded_chunks delta 2 verification_runs before 0
global history 200 total 11 first has filename True
verify 201 pdf_spreadsheet completed {'left_invoices': 1, 'right_invoices': 2, 'outcomes': {'matched': 1, 'unmatched_right': 1}, 'requires_review': 1, 'discrepancies': 0} seconds=0.16
   result matched 1.0 {'date': 1.0, 'total': 1.0, 'supplier': 1.0, 'invoice_number': 1.0} LIVE-0FBA17-P LIVE-0FBA17-P 2 None
   result unmatched_right None None None LIVE-0FBA17-X 3 None
verify same doc 422 VALIDATION_ERROR
text search total 1 snippet [('Toner', True)]
invoice search total 3 ['LIVE-0FBA17-P', 'LIVE-0FBA17-P', 'LIVE-0FBA17-X']
semantic sentence-transformers/all-MiniLM-L6-v2 seconds=26.11 [('live', 1, 0.309), ('live', 1, 0.223)]
cleaned up 2 documents; leftover runs 0 leftover chunks 0
first semantic after restart: http=200 seconds=1.517037
```

Notes on this output:
- Sending the same document on both sides is refused by request validation (`VALIDATION_ERROR`), before the service.
- The invoice search counts the PDF invoice and the matching ledger row under the same number, plus the second row.
- The first semantic query (26.11 s) included loading the model in the API process. Two later queries took 0.38 s and 0.09 s. After adding the warm-up (ADR-042), the API logged the background load at 27.6 s while healthy, and the first query after the restart took 1.5 s.

### Ruff

```
All checks passed!
113 files already formatted
```

### Not run in Phase 4

- Manual check of the pages in a browser (layout, keyboard use, the PDF preview iframe).
- Linux amd64.
- Dataset, evaluation and the 1,000-page benchmark (Phase 5).

## Phase 3 (2026-12-14)

Jobs, validation and the REST API. Same host and Docker VM. All commands below ran in this session; output is pasted as captured. The Groq key was never printed.

### Phase 3 summary

| Check | Result |
|---|---|
| `pytest -q` (all, rebuilt `docintel-backend:dev` image, no source mounts) | 249 passed in 80.15s (0:01:20) |
| `pytest -m unit` | 212 passed (37 deselected) |
| `pytest -m e2e` (real PostgreSQL and Valkey; Groq for the Phase 2 extraction tests) | 37 passed (212 deselected) |
| New: `tests/unit/test_validation_rules.py` | 26 passed |
| New: `tests/e2e/test_api_jobs.py` (TestClient on a migrated disposable database; pipeline run in-process; scripted LLM) | 20 passed |
| Live run through the Compose stack (HTTP upload to `backend`, real Celery worker, real Groq) | CSV and PDF processed; details below |
| `ruff check app tests scripts`, `ruff format --check app tests scripts` | All checks passed; 96 files already formatted |
| `docker compose build` + `up -d` | built; 5 services healthy; worker starts beat and runs the recovery sweep |
| `/health`, `/ready` | 200; `ready` with database, pgvector, queue, storage ok |
| OpenAPI export + `npm run gen:api` | types regenerated (15 paths) |
| Frontend `lint`, `typecheck`, `check:api`, `build` | all passed (exit 0) |

What the e2e API tests do and do not cover: they use the real database, real file storage and the real pipeline code, but Celery is replaced by a list dispatcher and the LLM by a scripted provider. Celery delivery and real Groq calls are covered by the live run below and by the Phase 2 Groq tests.

### New tests (verbose)

```
tests/unit/test_validation_rules.py::test_clean_invoice_has_no_results PASSED [  2%]
tests/unit/test_validation_rules.py::test_missing_required_field_is_error[invoice_number] PASSED [  4%]
tests/unit/test_validation_rules.py::test_missing_required_field_is_error[invoice_date] PASSED [  6%]
tests/unit/test_validation_rules.py::test_missing_required_field_is_error[supplier_name] PASSED [  8%]
tests/unit/test_validation_rules.py::test_missing_required_field_is_error[total] PASSED [ 10%]
tests/unit/test_validation_rules.py::test_missing_optional_field_is_warning[customer_name] PASSED [ 13%]
tests/unit/test_validation_rules.py::test_missing_optional_field_is_warning[tax] PASSED [ 15%]
tests/unit/test_validation_rules.py::test_missing_optional_field_is_warning[currency] PASSED [ 17%]
tests/unit/test_validation_rules.py::test_missing_subtotal_falls_back_to_line_sum_for_total PASSED [ 19%]
tests/unit/test_validation_rules.py::test_unparseable_amount_is_invalid_numeric PASSED [ 21%]
tests/unit/test_validation_rules.py::test_unparseable_date_is_invalid_date PASSED [ 23%]
tests/unit/test_validation_rules.py::test_ambiguous_date_is_error PASSED [ 26%]
tests/unit/test_validation_rules.py::test_ungrounded_value_reported_as_not_in_source PASSED [ 28%]
tests/unit/test_validation_rules.py::test_unknown_currency_code PASSED   [ 30%]
tests/unit/test_validation_rules.py::test_future_and_implausible_dates_are_warnings PASSED [ 32%]
tests/unit/test_validation_rules.py::test_negative_amounts_warn PASSED   [ 34%]
tests/unit/test_validation_rules.py::test_tax_exceeding_subtotal_warns PASSED [ 36%]
tests/unit/test_validation_rules.py::test_line_amount_mismatch_and_tolerance PASSED [ 39%]
tests/unit/test_validation_rules.py::test_line_amount_missing_warns PASSED [ 41%]
tests/unit/test_validation_rules.py::test_subtotal_mismatch PASSED       [ 43%]
tests/unit/test_validation_rules.py::test_total_mismatch_uses_decimal_not_float PASSED [ 45%]
tests/unit/test_validation_rules.py::test_total_mismatch_when_tax_missing_counts_zero PASSED [ 47%]
tests/unit/test_validation_rules.py::test_currency_inconsistent_in_document PASSED [ 50%]
tests/unit/test_validation_rules.py::test_duplicate_is_error_and_names_key_fields PASSED [ 52%]
tests/unit/test_validation_rules.py::test_extraction_review_reasons_force_review PASSED [ 54%]
tests/unit/test_validation_rules.py::test_multiple_injected_errors_all_reported PASSED [ 56%]
tests/e2e/test_api_jobs.py::test_upload_mixed_batch_accepts_valid_rejects_invalid PASSED [ 58%]
tests/e2e/test_api_jobs.py::test_upload_all_rejected_returns_details PASSED [ 60%]
tests/e2e/test_api_jobs.py::test_upload_too_many_files PASSED            [ 63%]
tests/e2e/test_api_jobs.py::test_upload_size_guard PASSED                [ 65%]
tests/e2e/test_api_jobs.py::test_single_file_over_limit_rejected_while_streaming PASSED [ 67%]
tests/e2e/test_api_jobs.py::test_csv_upload_process_and_read_everything PASSED [ 69%]
tests/e2e/test_api_jobs.py::test_validation_errors_mark_review_and_correction_revalidates PASSED [ 71%]
tests/e2e/test_api_jobs.py::test_line_item_correction_add_and_delete PASSED [ 73%]
tests/e2e/test_api_jobs.py::test_duplicate_invoice_across_documents PASSED [ 76%]
tests/e2e/test_api_jobs.py::test_list_filters_and_pagination PASSED      [ 78%]
tests/e2e/test_api_jobs.py::test_unknown_ids_return_404 PASSED           [ 80%]
tests/e2e/test_api_jobs.py::test_reprocess_rules PASSED                  [ 82%]
tests/e2e/test_api_jobs.py::test_reprocess_with_corrections_needs_force PASSED [ 84%]
tests/e2e/test_api_jobs.py::test_enqueue_is_idempotent_and_claim_is_exclusive PASSED [ 86%]
tests/e2e/test_api_jobs.py::test_stuck_job_recovery PASSED               [ 89%]
tests/e2e/test_api_jobs.py::test_broker_outage_leaves_job_queued PASSED  [ 91%]
tests/e2e/test_api_jobs.py::test_corrupt_pdf_fails_with_code PASSED      [ 93%]
tests/e2e/test_api_jobs.py::test_pdf_with_llm_completes_and_records_usage PASSED [ 95%]
tests/e2e/test_api_jobs.py::test_transient_llm_error_retries_then_gives_review PASSED [ 97%]
tests/e2e/test_api_jobs.py::test_transient_infra_error_requeues_then_fails PASSED [100%]
============================== 46 passed in 8.05s ==============================
```

### Live run through the running stack

Script: uploads a synthetic CSV (two invoices, one with a total of 221.00 instead of 220.00) and a one-page synthetic PDF in one request to `http://backend:8000`, polls `/status` until both leave queued/processing, prints invoices and history, then deletes the documents it created (rows cascade, stored files removed). The script lives outside the repo (session scratch space) and is not committed.

```
upload 201 {'accepted': 2, 'rejected': 0}
doc=7c22f2a4 status=requires_review progress=100 attempts=1 llm_requests=0 tokens_in=0 tokens_out=0 seconds=13.3
   invoice LIVE-888183-1 110.0000 USD ok []
   invoice LIVE-888183-2 221.0000 USD review ['TOTAL_MISMATCH']
   history ['job_queued', 'job_started', 'stage_started', 'stage_completed', 'stage_started', 'stage_completed', 'stage_started', 'stage_completed', 'job_requires_review']
doc=feb310a5 status=completed progress=100 attempts=1 llm_requests=1 tokens_in=1201 tokens_out=751 seconds=13.5
   invoice LIVE-888183-P 110.0000 USD ok []
   history ['job_queued', 'job_started', 'stage_started', 'stage_completed', 'stage_started', 'stage_completed', 'stage_started', 'stage_completed', 'job_completed']
stats 200
cleaned up 2 documents
```

After cleanup: `documents` = 0, `processing_jobs` = 0, no files under `storage/` except `.gitkeep`.

Worker log at start (trimmed to the relevant lines):

```
celery@… v5.6.3 (recovery)
  . jobs.recover
"logger": "celery.beat", "msg": "beat: Starting..."
"msg": "celery@… ready."
"msg": "Task jobs.recover[…] succeeded in 0.667…s: {'requeued': 0, 'failed': 0, 'redispatched': 0}"
```

### Not run in Phase 3

- Killing a worker mid-job and watching recovery in the live stack: NOT RUN (recovery is covered by e2e tests that simulate a stale heartbeat).
- Original-file preview embedded in a browser: NOT RUN (no UI page yet).
- Load or concurrency tests of the API: NOT RUN.

## Phase 2 (2026-12-14)

Document processing and extraction. Same host and Docker VM as Phase 1. All commands below ran in this session; output is pasted as captured, with ANSI colour codes stripped. The Groq key was never printed. Only `x-ratelimit-*` headers are shown.

### Phase 2 summary

| Check | Result |
|---|---|
| `pytest -v` (all, inside the rebuilt `docintel-backend:dev` image, no source mounts) | 203 passed, 0 skipped, 0 warnings |
| `pytest -m unit` | 186 passed (17 deselected) |
| `pytest -m e2e` (real PostgreSQL, Valkey, Celery worker, Groq) | 17 passed (186 deselected) |
| `ruff check app tests scripts` | All checks passed |
| Groq verification (`scripts/verify_groq.py`) | model available; strict `json_schema` OK; synthetic INV-001 matched |
| Real-Groq e2e: two-invoice hybrid PDF (digital + scanned) | passed; 2 requests, 2,431 prompt / 1,663 completion tokens, 0 retries, 0 429s; cached re-run made 0 requests |
| Real-Groq e2e: prompt-injection document | passed; 1 request, 1,241 prompt / 960 completion tokens |
| `docker compose build` + `up -d` after the change | built; 5 services healthy |
| `/health`, `/ready` | 200 `ok`; `ready` with database, pgvector, queue, storage ok |
| OpenAPI schema vs `frontend/openapi.json` | unchanged (no API changes in Phase 2), so the generated frontend types remain valid |
| Mermaid diagrams (mermaid-cli 12.2.0) | 6 of 6 render |
| Frontend lint / typecheck / build | not re-run: no frontend files changed in Phase 2 |

Token figures come from the test's own `LlmUsage` counters, printed with `pytest -s` in the run that preceded the full suite. The full suite and the `-m e2e` run each repeated the two Groq tests, with new random invoice numbers each time.

Tests per Phase 2 file (from the full run):

| File | Marker | Passed |
|---|---|---|
| `test_file_validation.py` | unit | 33 |
| `test_pdf_processing.py` | unit | 13 |
| `test_ocr_images.py` | unit | 12 |
| `test_spreadsheet_parsing.py` | unit | 18 |
| `test_normalize.py` | unit | 29 |
| `test_boundaries.py` | unit | 18 |
| `test_llm_provider.py` | unit | 20 |
| `test_extractor.py` | unit | 16 |
| `test_column_mapping.py` | unit | 9 |
| `test_processing_pipeline.py` | e2e | 5 |
| `test_groq_extraction.py` | e2e | 2 |

### Groq verification

Command: `docker compose run --rm --no-deps -T -v ./scripts:/app/scripts -e PYTHONPATH=/app backend python scripts/verify_groq.py`

```text
models listed: 11
target model 'openai/gpt-oss-120b' available: True
gpt-oss models: ['openai/gpt-oss-120b', 'openai/gpt-oss-20b', 'openai/gpt-oss-safeguard-20b']
HTTP status: 200
response model: openai/gpt-oss-120b
finish_reason: stop
validated output: {"invoice_number":"INV-001","subtotal":"100.00","tax":"10.00","total":"110.00","currency":"USD"}
matches expected values: True
usage: prompt_tokens=317 completion_tokens=196 total=513
x-ratelimit headers: {
  "x-ratelimit-limit-requests": "1000",
  "x-ratelimit-limit-tokens": "8000",
  "x-ratelimit-remaining-requests": "993",
  "x-ratelimit-remaining-tokens": "6859",
  "x-ratelimit-reset-requests": "10m4.8s",
  "x-ratelimit-reset-tokens": "8.557s"
}
```

This was the second run of the script in this session. The first run, before any other Groq calls, showed `remaining-requests: 999`, `remaining-tokens: 7331` and 511 total tokens.

### Real-Groq e2e tests

Command: `docker compose --profile test run --rm -T -v ./backend/app:/app/app -v ./backend/tests:/app/tests ... tests pytest tests/e2e/test_groq_extraction.py -v -s`

```text
LLM usage: requests=2 tokens_in=2431 tokens_out=1663 retries=0 rate_limited=0 repairs=0
PASSED
injection test usage: requests=1 tokens_in=1241 tokens_out=960
PASSED
============================== 2 passed in 17.43s ==============================
```

### HTTP checks after rebuild

```text
$ curl -s -i http://127.0.0.1:8000/health | head -1; curl -s http://127.0.0.1:8000/health
HTTP/1.1 200 OK
{"status":"ok"}
$ curl -s http://127.0.0.1:8000/ready
{"status":"ready","checks":{"database":"ok","pgvector":"ok","queue":"ok","storage":"ok"}}
openapi schema unchanged vs frontend/openapi.json: True
```

### Mermaid

```text
architecture_1.mmd OK   216172 bytes
architecture_2.mmd OK   221972 bytes
architecture_3.mmd OK   215460 bytes
architecture_4.mmd OK   224077 bytes
architecture_5.mmd OK   210072 bytes
database_schema_1.mmd OK   605171 bytes
```

### Full suite

Command: `docker compose --profile test run --rm -T tests pytest -v -p no:cacheprovider -rs`

<details><summary>203 test lines (click to expand)</summary>

```text
============================= test session starts ==============================
platform linux -- Python 3.11.14, pytest-9.1.0, pluggy-1.7.0 -- /usr/local/bin/python
rootdir: /app
configfile: pytest.ini
testpaths: tests
plugins: anyio-4.16.0
collecting ... collected 203 items

tests/e2e/test_database.py::test_database_connectivity PASSED            [  0%]
tests/e2e/test_database.py::test_pgvector_extension_installed PASSED     [  0%]
tests/e2e/test_database.py::test_database_is_at_migration_head PASSED    [  1%]
tests/e2e/test_database.py::test_required_tables_exist PASSED            [  1%]
tests/e2e/test_database.py::test_embedding_column_is_vector_384 PASSED   [  2%]
tests/e2e/test_database.py::test_search_indexes_exist PASSED             [  2%]
tests/e2e/test_groq_extraction.py::test_multi_invoice_hybrid_pdf_end_to_end PASSED [  3%]
tests/e2e/test_groq_extraction.py::test_prompt_injection_in_document_is_ignored PASSED [  3%]
tests/e2e/test_migration_cycle.py::test_upgrade_matches_models_and_constraints_hold PASSED [  4%]
tests/e2e/test_migration_cycle.py::test_downgrade_and_reupgrade PASSED   [  4%]
tests/e2e/test_processing_pipeline.py::test_hybrid_pdf_pages_persisted_and_searchable PASSED [  5%]
tests/e2e/test_processing_pipeline.py::test_reprocessing_replaces_pages PASSED [  5%]
tests/e2e/test_processing_pipeline.py::test_duplicate_upload_is_linked PASSED [  6%]
tests/e2e/test_processing_pipeline.py::test_corrupt_file_records_error_code PASSED [  6%]
tests/e2e/test_processing_pipeline.py::test_workbook_pages_and_mapped_invoices_persisted PASSED [  7%]
tests/e2e/test_services.py::test_readiness_with_real_dependencies PASSED [  7%]
tests/e2e/test_services.py::test_worker_executes_smoke_task PASSED       [  8%]
tests/unit/test_app.py::test_openapi_lists_health_routes PASSED          [  8%]
tests/unit/test_app.py::test_health_ok_with_security_headers PASSED      [  9%]
tests/unit/test_app.py::test_safe_request_id_is_echoed_and_unsafe_replaced PASSED [  9%]
tests/unit/test_app.py::test_not_found_uses_error_schema PASSED          [ 10%]
tests/unit/test_app.py::test_unhandled_error_is_generic PASSED           [ 10%]
tests/unit/test_app.py::test_cors_allows_only_configured_origin PASSED   [ 11%]
tests/unit/test_app.py::test_ready_reports_503_when_a_dependency_fails PASSED [ 11%]
tests/unit/test_app.py::test_ready_reports_200_when_all_ok PASSED        [ 12%]
tests/unit/test_app.py::test_storage_check_detects_unwritable_dir PASSED [ 12%]
tests/unit/test_boundaries.py::test_signals PASSED                       [ 13%]
tests/unit/test_boundaries.py::test_invoice_date_is_not_taken_as_number PASSED [ 13%]
tests/unit/test_boundaries.py::test_two_single_page_invoices PASSED      [ 14%]
tests/unit/test_boundaries.py::test_invoice_spanning_pages_with_page_markers PASSED [ 14%]
tests/unit/test_boundaries.py::test_continuation_without_markers_uses_repeated_invoice_number PASSED [ 15%]
tests/unit/test_boundaries.py::test_unmarked_continuation_page_joins_current_invoice PASSED [ 15%]
tests/unit/test_boundaries.py::test_page_after_total_without_signals_is_ambiguous PASSED [ 16%]
tests/unit/test_boundaries.py::test_terms_page_after_total_joins_as_ambiguous PASSED [ 16%]
tests/unit/test_boundaries.py::test_supplier_change_after_total_starts_ambiguous_unit PASSED [ 17%]
tests/unit/test_boundaries.py::test_blank_pages_attach_to_current_unit PASSED [ 17%]
tests/unit/test_boundaries.py::test_document_without_invoice_number_is_ambiguous PASSED [ 18%]
tests/unit/test_boundaries.py::test_llm_fallback_resolves_only_ambiguous_group PASSED [ 18%]
tests/unit/test_boundaries.py::test_invalid_llm_answer_keeps_rule_split[{"invoice_start_pages": [2]}] PASSED [ 19%]
tests/unit/test_boundaries.py::test_invalid_llm_answer_keeps_rule_split[{"invoice_start_pages": [1, 9]}] PASSED [ 19%]
tests/unit/test_boundaries.py::test_invalid_llm_answer_keeps_rule_split[not json] PASSED [ 20%]
tests/unit/test_boundaries.py::test_invalid_llm_answer_keeps_rule_split[reply3] PASSED [ 20%]
tests/unit/test_boundaries.py::test_llm_fallback_answer_is_cached PASSED [ 21%]
tests/unit/test_boundaries.py::test_no_provider_means_rules_only PASSED  [ 21%]
tests/unit/test_column_mapping.py::test_header_synonyms PASSED           [ 22%]
tests/unit/test_column_mapping.py::test_one_row_per_invoice_with_title_rows PASSED [ 22%]
tests/unit/test_column_mapping.py::test_amount_column_is_total_when_no_line_columns PASSED [ 23%]
tests/unit/test_column_mapping.py::test_line_item_rows_grouped_by_invoice PASSED [ 23%]
tests/unit/test_column_mapping.py::test_conflicting_repeated_values_are_uncertain PASSED [ 24%]
tests/unit/test_column_mapping.py::test_ambiguous_and_bad_values PASSED  [ 24%]
tests/unit/test_column_mapping.py::test_mapping_fails_without_invoice_number_column PASSED [ 25%]
tests/unit/test_column_mapping.py::test_failed_mapping_without_llm_reports_error PASSED [ 25%]
tests/unit/test_column_mapping.py::test_mapped_tables_need_no_llm PASSED [ 26%]
tests/unit/test_config.py::test_defaults_are_valid PASSED                [ 26%]
tests/unit/test_config.py::test_reads_environment PASSED                 [ 27%]
tests/unit/test_config.py::test_empty_groq_key_means_not_configured PASSED [ 27%]
tests/unit/test_config.py::test_groq_key_is_never_rendered PASSED        [ 28%]
tests/unit/test_config.py::test_wildcard_cors_rejected PASSED            [ 28%]
tests/unit/test_config.py::test_verification_weights_must_sum_to_one PASSED [ 29%]
tests/unit/test_config.py::test_review_threshold_not_above_auto_match PASSED [ 29%]
tests/unit/test_extractor.py::test_schema_and_pydantic_model_agree PASSED [ 30%]
tests/unit/test_extractor.py::test_happy_path_normalises_types PASSED    [ 30%]
tests/unit/test_extractor.py::test_missing_values_stay_null_and_flag_review PASSED [ 31%]
tests/unit/test_extractor.py::test_invented_values_are_removed_by_grounding PASSED [ 31%]
tests/unit/test_extractor.py::test_ambiguous_date_not_guessed PASSED     [ 32%]
tests/unit/test_extractor.py::test_unparseable_amount_becomes_uncertain PASSED [ 32%]
tests/unit/test_extractor.py::test_one_repair_retry_on_malformed_json PASSED [ 33%]
tests/unit/test_extractor.py::test_repair_after_provider_schema_error PASSED [ 33%]
tests/unit/test_extractor.py::test_second_malformed_reply_fails_with_code PASSED [ 33%]
tests/unit/test_extractor.py::test_cache_hit_skips_provider PASSED       [ 34%]
tests/unit/test_extractor.py::test_only_validated_output_is_cached PASSED [ 34%]
tests/unit/test_extractor.py::test_long_input_is_truncated_and_flagged PASSED [ 35%]
tests/unit/test_extractor.py::test_fit_pages_keeps_head_and_tail PASSED  [ 35%]
tests/unit/test_extractor.py::test_system_prompt_marks_document_as_untrusted PASSED [ 36%]
tests/unit/test_extractor.py::test_document_cannot_break_out_of_data_block PASSED [ 36%]
tests/unit/test_extractor.py::test_injected_values_not_in_source_are_dropped PASSED [ 37%]
tests/unit/test_file_validation.py::test_detect_type_by_magic_bytes[%PDF-1.4-pdf] PASSED [ 37%]
tests/unit/test_file_validation.py::test_detect_type_by_magic_bytes[\x89PNG\r\n\x1a\nxxxx-png] PASSED [ 38%]
tests/unit/test_file_validation.py::test_detect_type_by_magic_bytes[\xff\xd8\xff\xe0-jpg] PASSED [ 38%]
tests/unit/test_file_validation.py::test_detect_type_by_magic_bytes[II*\x00-tiff] PASSED [ 39%]
tests/unit/test_file_validation.py::test_detect_type_by_magic_bytes[MM\x00*-tiff] PASSED [ 39%]
tests/unit/test_file_validation.py::test_detect_type_by_magic_bytes[PK\x03\x04-zip] PASSED [ 40%]
tests/unit/test_file_validation.py::test_detect_type_by_magic_bytes[\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1-ole2] PASSED [ 40%]
tests/unit/test_file_validation.py::test_detect_type_by_magic_bytes[a,b,c\n1,2,3\n-text] PASSED [ 41%]
tests/unit/test_file_validation.py::test_detect_type_by_magic_bytes[\x00\x01\x02binary-None] PASSED [ 41%]
tests/unit/test_file_validation.py::test_stores_pdf_under_generated_path_with_sha256 PASSED [ 42%]
tests/unit/test_file_validation.py::test_xlsx_accepted_and_checked_as_workbook PASSED [ 42%]
tests/unit/test_file_validation.py::test_csv_accepted_with_windows_mime PASSED [ 43%]
tests/unit/test_file_validation.py::test_rejections_have_specific_codes[-empty.pdf-application/pdf-EMPTY_FILE] PASSED [ 43%]
tests/unit/test_file_validation.py::test_rejections_have_specific_codes[%PDF-1.7\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n-invoice.exe-application/pdf-UNSUPPORTED_FILE_TYPE] PASSED [ 44%]
tests/unit/test_file_validation.py::test_rejections_have_specific_codes[%PDF-1.7\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n-invoice-None-UNSUPPORTED_FILE_TYPE] PASSED [ 44%]
tests/unit/test_file_validation.py::test_rejections_have_specific_codes[\x89PNG\r\n\x1a\n\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00-invoice.pdf-application/pdf-EXTENSION_MISMATCH] PASSED [ 45%]
tests/unit/test_file_validation.py::test_rejections_have_specific_codes[%PDF-1.7\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n-invoice.pdf-image/png-MIME_MISMATCH] PASSED [ 45%]
tests/unit/test_file_validation.py::test_rejections_have_specific_codes[\x00\x01\x02\x03binary-data.csv-text/csv-EXTENSION_MISMATCH] PASSED [ 46%]
tests/unit/test_file_validation.py::test_rejections_have_specific_codes[PK\x03\x04garbage-book.xlsx-None-CORRUPT_FILE] PASSED [ 46%]
tests/unit/test_file_validation.py::test_rejections_have_specific_codes[%PDF-1.7\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n-book.xlsx-None-EXTENSION_MISMATCH] PASSED [ 47%]
tests/unit/test_file_validation.py::test_rejections_have_specific_codes[\x89PNG\r\n\x1a\n-scan.jpg-image/jpeg-EXTENSION_MISMATCH] PASSED [ 47%]
tests/unit/test_file_validation.py::test_size_limit_is_enforced_while_streaming PASSED [ 48%]
tests/unit/test_file_validation.py::test_zip_that_is_not_a_workbook PASSED [ 48%]
tests/unit/test_file_validation.py::test_zip_bomb_guard PASSED           [ 49%]
tests/unit/test_file_validation.py::test_password_protected_xlsx_detected PASSED [ 49%]
tests/unit/test_file_validation.py::test_sanitize_filename[invoice.pdf-invoice.pdf] PASSED [ 50%]
tests/unit/test_file_validation.py::test_sanitize_filename[C:\\Users\\x\\scan 01.PNG-scan 01.PNG] PASSED [ 50%]
tests/unit/test_file_validation.py::test_sanitize_filename[../../../etc/passwd-passwd] PASSED [ 51%]
tests/unit/test_file_validation.py::test_sanitize_filename[bad\x00name\r\n.csv-badname.csv] PASSED [ 51%]
tests/unit/test_file_validation.py::test_sanitize_filename[  ...  -upload] PASSED [ 52%]
tests/unit/test_file_validation.py::test_sanitize_filename[<script>.pdf-_script_.pdf] PASSED [ 52%]
tests/unit/test_file_validation.py::test_sanitize_filename[xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx.pdf-xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx.pdf] PASSED [ 53%]
tests/unit/test_file_validation.py::test_resolve_stored_path_refuses_escape PASSED [ 53%]
tests/unit/test_llm_provider.py::test_success_records_usage_and_strict_schema_request PASSED [ 54%]
tests/unit/test_llm_provider.py::test_json_object_mode PASSED            [ 54%]
tests/unit/test_llm_provider.py::test_429_honours_retry_after PASSED     [ 55%]
tests/unit/test_llm_provider.py::test_429_with_long_reset_fails_fast PASSED [ 55%]
tests/unit/test_llm_provider.py::test_timeouts_are_retried_with_bounded_attempts PASSED [ 56%]
tests/unit/test_llm_provider.py::test_server_error_then_success PASSED   [ 56%]
tests/unit/test_llm_provider.py::test_schema_validation_failure_is_output_error PASSED [ 57%]
tests/unit/test_llm_provider.py::test_other_400_is_not_retried PASSED    [ 57%]
tests/unit/test_llm_provider.py::test_auth_error PASSED                  [ 58%]
tests/unit/test_llm_provider.py::test_truncated_output_is_output_error PASSED [ 58%]
tests/unit/test_llm_provider.py::test_throttles_when_token_window_is_spent PASSED [ 59%]
tests/unit/test_llm_provider.py::test_missing_key_refused PASSED         [ 59%]
tests/unit/test_llm_provider.py::test_key_not_in_repr_or_errors PASSED   [ 60%]
tests/unit/test_llm_provider.py::test_parse_reset[1m26.4s-86.4] PASSED   [ 60%]
tests/unit/test_llm_provider.py::test_parse_reset[5.017s-5.017] PASSED   [ 61%]
tests/unit/test_llm_provider.py::test_parse_reset[120ms-0.12] PASSED     [ 61%]
tests/unit/test_llm_provider.py::test_parse_reset[2-2.0] PASSED          [ 62%]
tests/unit/test_llm_provider.py::test_parse_reset[1h2m-3720.0] PASSED    [ 62%]
tests/unit/test_llm_provider.py::test_parse_reset[None-None] PASSED      [ 63%]
tests/unit/test_llm_provider.py::test_parse_reset[x-None] PASSED         [ 63%]
tests/unit/test_normalize.py::test_parse_decimal[110.00-expected0] PASSED [ 64%]
tests/unit/test_normalize.py::test_parse_decimal[1,234.50-expected1] PASSED [ 64%]
tests/unit/test_normalize.py::test_parse_decimal[1.234,50-expected2] PASSED [ 65%]
tests/unit/test_normalize.py::test_parse_decimal[$ 99-expected3] PASSED  [ 65%]
tests/unit/test_normalize.py::test_parse_decimal[\u20ac12,5-expected4] PASSED [ 66%]
tests/unit/test_normalize.py::test_parse_decimal[(12.00)-expected5] PASSED [ 66%]
tests/unit/test_normalize.py::test_parse_decimal[-3.10-expected6] PASSED [ 66%]
tests/unit/test_normalize.py::test_parse_decimal[USD 1,000,000.01-expected7] PASSED [ 67%]
tests/unit/test_normalize.py::test_parse_decimal[7-expected8] PASSED     [ 67%]
tests/unit/test_normalize.py::test_parse_decimal[0.1-expected9] PASSED   [ 68%]
tests/unit/test_normalize.py::test_parse_decimal[-None] PASSED           [ 68%]
tests/unit/test_normalize.py::test_parse_decimal[None-None] PASSED       [ 69%]
tests/unit/test_normalize.py::test_parse_decimal[abc-None] PASSED        [ 69%]
tests/unit/test_normalize.py::test_parse_decimal[1.2.3-None] PASSED      [ 70%]
tests/unit/test_normalize.py::test_parse_decimal[12,34,56-None] PASSED   [ 70%]
tests/unit/test_normalize.py::test_numbers_in_text_covers_both_separators PASSED [ 71%]
tests/unit/test_normalize.py::test_numbers_in_text_keeps_columns_apart PASSED [ 71%]
tests/unit/test_normalize.py::test_parse_date[2026-01-15-expected0] PASSED [ 72%]
tests/unit/test_normalize.py::test_parse_date[15 January 2026-expected1] PASSED [ 72%]
tests/unit/test_normalize.py::test_parse_date[Jan 15, 2026-expected2] PASSED [ 73%]
tests/unit/test_normalize.py::test_parse_date[January 15th, 2026-expected3] PASSED [ 73%]
tests/unit/test_normalize.py::test_parse_date[15/01/2026-expected4] PASSED [ 74%]
tests/unit/test_normalize.py::test_parse_date[01/15/2026-expected5] PASSED [ 74%]
tests/unit/test_normalize.py::test_parse_date[03/04/2026-expected6] PASSED [ 75%]
tests/unit/test_normalize.py::test_parse_date[05/05/2026-expected7] PASSED [ 75%]
tests/unit/test_normalize.py::test_parse_date[31/02/2026-expected8] PASSED [ 76%]
tests/unit/test_normalize.py::test_parse_date[not a date-expected9] PASSED [ 76%]
tests/unit/test_normalize.py::test_parse_date[2026-01-15T10:00:00-expected10] PASSED [ 77%]
tests/unit/test_normalize.py::test_normalizers PASSED                    [ 77%]
tests/unit/test_ocr_images.py::test_rapidocr_reads_clean_invoice_text PASSED [ 78%]
tests/unit/test_ocr_images.py::test_rapidocr_on_skewed_noisy_jpeg PASSED [ 78%]
tests/unit/test_ocr_images.py::test_low_resolution_input_is_upscaled PASSED [ 79%]
tests/unit/test_ocr_images.py::test_multi_frame_tiff_gives_one_page_per_frame PASSED [ 79%]
tests/unit/test_ocr_images.py::test_truncated_image_is_corrupt PASSED    [ 80%]
tests/unit/test_ocr_images.py::test_oversized_image_rejected PASSED      [ 80%]
tests/unit/test_ocr_images.py::test_estimate_skew_recovers_rotation[-6.0] PASSED [ 81%]
tests/unit/test_ocr_images.py::test_estimate_skew_recovers_rotation[-2.5] PASSED [ 81%]
tests/unit/test_ocr_images.py::test_estimate_skew_recovers_rotation[0.0] PASSED [ 82%]
tests/unit/test_ocr_images.py::test_estimate_skew_recovers_rotation[3.0] PASSED [ 82%]
tests/unit/test_ocr_images.py::test_estimate_skew_recovers_rotation[7.5] PASSED [ 83%]
tests/unit/test_ocr_images.py::test_preprocess_outputs_grayscale_and_scale PASSED [ 83%]
tests/unit/test_ocr_interface.py::test_engine_is_abstract PASSED         [ 84%]
tests/unit/test_ocr_interface.py::test_result_text_and_confidence PASSED [ 84%]
tests/unit/test_pdf_processing.py::test_digital_pages_are_not_ocred PASSED [ 85%]
tests/unit/test_pdf_processing.py::test_hybrid_pdf_ocrs_only_scanned_pages PASSED [ 85%]
tests/unit/test_pdf_processing.py::test_page_level_ocr_failure_does_not_stop_document PASSED [ 86%]
tests/unit/test_pdf_processing.py::test_batches_cover_every_page_once PASSED [ 86%]
tests/unit/test_pdf_processing.py::test_password_protected_pdf PASSED    [ 87%]
tests/unit/test_pdf_processing.py::test_corrupt_pdf PASSED               [ 87%]
tests/unit/test_pdf_processing.py::test_page_limit PASSED                [ 88%]
tests/unit/test_pdf_processing.py::test_choose_method_heuristic[metrics0-digital] PASSED [ 88%]
tests/unit/test_pdf_processing.py::test_choose_method_heuristic[metrics1-ocr] PASSED [ 89%]
tests/unit/test_pdf_processing.py::test_choose_method_heuristic[metrics2-ocr] PASSED [ 89%]
tests/unit/test_pdf_processing.py::test_choose_method_heuristic[metrics3-ocr] PASSED [ 90%]
tests/unit/test_pdf_processing.py::test_choose_method_heuristic[metrics4-ocr] PASSED [ 90%]
tests/unit/test_pdf_processing.py::test_choose_method_heuristic[metrics5-digital] PASSED [ 91%]
tests/unit/test_spreadsheet_parsing.py::test_xlsx_all_sheets_with_row_numbers PASSED [ 91%]
tests/unit/test_spreadsheet_parsing.py::test_xls_parsed_with_dates PASSED [ 92%]
tests/unit/test_spreadsheet_parsing.py::test_corrupt_xlsx PASSED         [ 92%]
tests/unit/test_spreadsheet_parsing.py::test_corrupt_xls PASSED          [ 93%]
tests/unit/test_spreadsheet_parsing.py::test_csv_encoding_and_delimiter_detection[Invoice Number,Supplier,Total\nINV-1,Caf\xe9 Lumi\xe8re,10.00\n-utf-8-,] PASSED [ 93%]
tests/unit/test_spreadsheet_parsing.py::test_csv_encoding_and_delimiter_detection[Invoice Number;Supplier;Total\nINV-1;Caf\xe9 Lumi\xe8re;10,00\n-cp1252-;] PASSED [ 94%]
tests/unit/test_spreadsheet_parsing.py::test_csv_encoding_and_delimiter_detection[Invoice Number\tSupplier\tTotal\nINV-1\tCaf\xe9 Lumi\xe8re\t10.00\n-utf-16-\t] PASSED [ 94%]
tests/unit/test_spreadsheet_parsing.py::test_csv_encoding_and_delimiter_detection[\ufeffInvoice Number|Supplier|Total\nINV-1|Caf\xe9 Lumi\xe8re|10.00\n-utf-8-|] PASSED [ 95%]
tests/unit/test_spreadsheet_parsing.py::test_csv_quoted_multiline_fields_keep_record_numbers PASSED [ 95%]
tests/unit/test_spreadsheet_parsing.py::test_empty_csv PASSED            [ 96%]
tests/unit/test_spreadsheet_parsing.py::test_row_limit PASSED            [ 96%]
tests/unit/test_spreadsheet_parsing.py::test_detect_delimiter_fallback PASSED [ 97%]
tests/unit/test_spreadsheet_parsing.py::test_cell_to_str[None-] PASSED   [ 97%]
tests/unit/test_spreadsheet_parsing.py::test_cell_to_str[110.0-110] PASSED [ 98%]
tests/unit/test_spreadsheet_parsing.py::test_cell_to_str[0.30000000000000004-0.30000000000000004] PASSED [ 98%]
tests/unit/test_spreadsheet_parsing.py::test_cell_to_str[99.99-99.99] PASSED [ 99%]
tests/unit/test_spreadsheet_parsing.py::test_cell_to_str[True-TRUE] PASSED [ 99%]
tests/unit/test_spreadsheet_parsing.py::test_cell_to_str[ x -x] PASSED   [100%]

======================== 203 passed in 67.42s (0:01:07) ========================
```

</details>

## Phase 1 summary

| Check | Result |
|---|---|
| `pytest -m unit` | 18 passed |
| `pytest -m e2e` (real PostgreSQL, Valkey, Celery worker) | 10 passed |
| `pytest -v` (all) | 28 passed, 0 warnings |
| `docker compose config / build / up -d / ps` | valid / built / 5 services healthy, migrate exited 0 |
| Migration on fresh DB | `0001 (head)`, pgvector 0.8.1, 11 tables |
| `curl /health`, `curl /ready` | 200 `ok`, 200 `ready` (all 4 checks ok) |
| Frontend lint / typecheck / API types / build | exit 0 / 0 / 0 / 0 |
| Frontend routes in container | 9 routes return 200 |
| Mermaid diagrams (mermaid-cli 12.2.0) | 6 of 6 render |
| Groq | NOT VERIFIED: GROQ_API_KEY is not configured |

## Backend tests

### Full suite (inside `docintel-backend:dev`, after the final rebuild)

Command: `docker compose --profile test run --rm -T tests pytest -v`

```text
 Container docintel-valkey-1  Running
 Container docintel-db-1  Running
 Container docintel-db-1  Waiting
 Container docintel-db-1  Healthy
 Container docintel-migrate-1  Starting
 Container docintel-migrate-1  Started
============================= test session starts ==============================
platform linux -- Python 3.11.14, pytest-9.1.0, pluggy-1.7.0 -- /usr/local/bin/python
cachedir: .pytest_cache
rootdir: /app
configfile: pytest.ini
testpaths: tests
plugins: anyio-4.16.0
collecting ... collected 28 items

tests/e2e/test_database.py::test_database_connectivity PASSED            [  3%]
tests/e2e/test_database.py::test_pgvector_extension_installed PASSED     [  7%]
tests/e2e/test_database.py::test_database_is_at_migration_head PASSED    [ 10%]
tests/e2e/test_database.py::test_required_tables_exist PASSED            [ 14%]
tests/e2e/test_database.py::test_embedding_column_is_vector_384 PASSED   [ 17%]
tests/e2e/test_database.py::test_search_indexes_exist PASSED             [ 21%]
tests/e2e/test_migration_cycle.py::test_upgrade_matches_models_and_constraints_hold PASSED [ 25%]
tests/e2e/test_migration_cycle.py::test_downgrade_and_reupgrade PASSED   [ 28%]
tests/e2e/test_services.py::test_readiness_with_real_dependencies PASSED [ 32%]
tests/e2e/test_services.py::test_worker_executes_smoke_task PASSED       [ 35%]
tests/unit/test_app.py::test_openapi_lists_health_routes PASSED          [ 39%]
tests/unit/test_app.py::test_health_ok_with_security_headers PASSED      [ 42%]
tests/unit/test_app.py::test_safe_request_id_is_echoed_and_unsafe_replaced PASSED [ 46%]
tests/unit/test_app.py::test_not_found_uses_error_schema PASSED          [ 50%]
tests/unit/test_app.py::test_unhandled_error_is_generic PASSED           [ 53%]
tests/unit/test_app.py::test_cors_allows_only_configured_origin PASSED   [ 57%]
tests/unit/test_app.py::test_ready_reports_503_when_a_dependency_fails PASSED [ 60%]
tests/unit/test_app.py::test_ready_reports_200_when_all_ok PASSED        [ 64%]
tests/unit/test_app.py::test_storage_check_detects_unwritable_dir PASSED [ 67%]
tests/unit/test_config.py::test_defaults_are_valid PASSED                [ 71%]
tests/unit/test_config.py::test_reads_environment PASSED                 [ 75%]
tests/unit/test_config.py::test_empty_groq_key_means_not_configured PASSED [ 78%]
tests/unit/test_config.py::test_groq_key_is_never_rendered PASSED        [ 82%]
tests/unit/test_config.py::test_wildcard_cors_rejected PASSED            [ 85%]
tests/unit/test_config.py::test_verification_weights_must_sum_to_one PASSED [ 89%]
tests/unit/test_config.py::test_review_threshold_not_above_auto_match PASSED [ 92%]
tests/unit/test_ocr_interface.py::test_engine_is_abstract PASSED         [ 96%]
tests/unit/test_ocr_interface.py::test_result_text_and_confidence PASSED [100%]

============================== 28 passed in 3.05s ==============================
```

### Unit only (trimmed to summary)

Command: `... pytest -v -m unit`

```text
tests/unit/test_ocr_interface.py::test_result_text_and_confidence PASSED [100%]

====================== 18 passed, 10 deselected in 1.90s =======================
```

### E2E only (trimmed to summary)

Command: `... pytest -v -m e2e`

```text
tests/e2e/test_services.py::test_worker_executes_smoke_task PASSED       [100%]

====================== 10 passed, 18 deselected in 3.25s =======================
```

## Docker Compose

### Config (validity, services, key lines)

Command: `docker compose config --quiet; docker compose config --services; docker compose config | grep ...`

```text
compose config: valid
db
migrate
valkey
backend
frontend
worker
1:name: docintel
55:    image: docintel-backend:local
63:        published: "8000"
88:    image: pgvector/pgvector:0.8.1-pg17-bookworm
118:    image: docintel-frontend:local
125:        published: "3000"
171:    image: docintel-backend:local
188:    image: valkey/valkey:8.1.4-alpine3.22
251:    image: docintel-backend:local
268:    name: docintel_app
270:    name: docintel_data
271:    internal: true
274:    name: docintel_model_cache
276:    name: docintel_pgdata
278:    name: docintel_valkey_data
```

### Build (tail)

Command: `docker compose build`

```text

#38 [frontend] resolving provenance for metadata file
#38 DONE 0.1s
 docintel-backend:local  Built
 docintel-backend:local  Built
 docintel-frontend:local  Built
 docintel-backend:local  Built
docker compose build  0.41s user 0.61s system 1% cpu 1:03.75 total
```

### Up

Command: `docker compose up -d`

```text
 Network docintel_app  Creating
 Network docintel_app  Created
 Volume docintel_valkey_data  Creating
 Volume docintel_valkey_data  Created
 Volume docintel_model_cache  Creating
 Volume docintel_model_cache  Created
 Container docintel-db-1  Running
 Container docintel-valkey-1  Creating
 Container docintel-migrate-1  Creating
 Container docintel-valkey-1  Created
 Container docintel-migrate-1  Created
 Container docintel-backend-1  Creating
 Container docintel-worker-1  Creating
 Container docintel-backend-1  Created
 Container docintel-frontend-1  Creating
 Container docintel-worker-1  Created
 Container docintel-frontend-1  Created
 Container docintel-db-1  Waiting
 Container docintel-valkey-1  Starting
 Container docintel-valkey-1  Started
 Container docintel-db-1  Healthy
 Container docintel-migrate-1  Starting
 Container docintel-migrate-1  Started
 Container docintel-migrate-1  Waiting
 Container docintel-valkey-1  Waiting
 Container docintel-valkey-1  Waiting
 Container docintel-migrate-1  Waiting
 Container docintel-migrate-1  Exited
 Container docintel-migrate-1  Exited
 Container docintel-valkey-1  Healthy
 Container docintel-valkey-1  Healthy
 Container docintel-worker-1  Starting
 Container docintel-backend-1  Starting
 Container docintel-backend-1  Started
 Container docintel-backend-1  Waiting
 Container docintel-worker-1  Started
 Container docintel-backend-1  Healthy
 Container docintel-frontend-1  Starting
 Container docintel-frontend-1  Started
```

### Status (final run)

Command: `docker compose ps -a`

```text
SERVICE    STATUS                      PORTS
backend    Up 26 seconds (healthy)     127.0.0.1:8000->8000/tcp
db         Up 8 minutes (healthy)      5432/tcp
frontend   Up 3 minutes (healthy)      127.0.0.1:3000->3000/tcp
migrate    Exited (0) 26 seconds ago   
valkey     Up 4 minutes (healthy)      6379/tcp
worker     Up 26 seconds (healthy)     8000/tcp
```

### Migration (fresh database)

Command: `docker compose logs migrate`

```text
migrate-1  | INFO  [alembic.runtime.migration] Context impl PostgresqlImpl.
migrate-1  | INFO  [alembic.runtime.migration] Will assume transactional DDL.
migrate-1  | INFO  [alembic.runtime.migration] Running upgrade  -> 0001, Initial schema: pgvector extension, 11 tables, constraints, full-text and vector indexes.
```

### Current revision

Command: `docker compose run --rm --no-deps migrate alembic current`

```text
0001 (head)
```

### pgvector version and table count

Command: `psql: select extname, extversion from pg_extension ...; select count(*) from information_schema.tables ...`

```text
vector|0.8.1
11
```

### Logs (last 30 of the --tail=100 capture)

Command: `docker compose logs --tail=100`

```text
frontend-1  | ✓ Ready in 0ms
frontend-1  | ✓ Running next.config took 2ms
backend-1   | {"ts": "2026-12-14T07:49:29.306953+00:00", "level": "INFO", "logger": "uvicorn.error", "msg": "Application startup complete."}
worker-1    |  
backend-1   | {"ts": "2026-12-14T07:49:29.315377+00:00", "level": "INFO", "logger": "uvicorn.error", "msg": "Uvicorn running on http://0.0.0.0:8000 (Press CTRL+C to quit)", "color_message": "Uvicorn running on \u001b[1m%s://%s:%d\u001b[0m (Press CTRL+C to quit)"}
backend-1   | {"ts": "2026-12-14T07:49:32.469183+00:00", "level": "INFO", "logger": "app.request", "msg": "request", "request_id": "d07de320555b4fa5ae97f340b939bb47", "method": "GET", "path": "/health", "status": 200, "duration_ms": 13.5}
backend-1   | {"ts": "2026-12-14T07:49:42.730345+00:00", "level": "INFO", "logger": "app.request", "msg": "request", "request_id": "fab0edbb91544bd99986eca80b04f48f", "method": "GET", "path": "/health", "status": 200, "duration_ms": 4.9}
backend-1   | {"ts": "2026-12-14T07:49:53.069386+00:00", "level": "INFO", "logger": "app.request", "msg": "request", "request_id": "4b07e228cd6d4ca88eec8aa1aab8c7df", "method": "GET", "path": "/health", "status": 200, "duration_ms": 4.3}
worker-1    |  -------------- celery@6a031844351f v5.6.3 (recovery)
worker-1    | --- ***** ----- 
worker-1    | -- ******* ---- Linux-6.12.54-linuxkit-aarch64-with-glibc2.36 2026-12-14 07:49:28
worker-1    | - *** --- * --- 
worker-1    | - ** ---------- [config]
worker-1    | - ** ---------- .> app:         docintel:0xffff97c4a350
worker-1    | - ** ---------- .> transport:   redis://:**@valkey:6379/0
worker-1    | - ** ---------- .> results:     redis://valkey:6379/1
worker-1    | - *** --- * --- .> concurrency: 2 (prefork)
worker-1    | -- ******* ---- .> task events: OFF (enable -E to monitor tasks in this worker)
worker-1    | --- ***** ----- 
worker-1    |  -------------- [queues]
worker-1    |                 .> celery           exchange=celery(direct) key=celery
worker-1    |                 
worker-1    | 
worker-1    | [tasks]
worker-1    |   . system.ping
worker-1    | 
worker-1    | {"ts": "2026-12-14T07:49:29.329944+00:00", "level": "INFO", "logger": "celery.worker.consumer.connection", "msg": "Connected to redis://:**@valkey:6379/0"}
worker-1    | {"ts": "2026-12-14T07:49:29.333423+00:00", "level": "INFO", "logger": "celery.worker.consumer.mingle", "msg": "mingle: searching for neighbors"}
worker-1    | {"ts": "2026-12-14T07:49:30.355665+00:00", "level": "INFO", "logger": "celery.worker.consumer.mingle", "msg": "mingle: all alone"}
worker-1    | {"ts": "2026-12-14T07:49:30.371859+00:00", "level": "INFO", "logger": "celery.apps.worker", "msg": "celery@6a031844351f ready."}
```

### Worker connected to broker

Command: `docker compose logs worker | grep ...`

```text
worker-1  |   . system.ping
worker-1  | {"ts": "2026-12-14T07:49:29.329944+00:00", "level": "INFO", "logger": "celery.worker.consumer.connection", "msg": "Connected to redis://:**@valkey:6379/0"}
worker-1  | {"ts": "2026-12-14T07:49:30.371859+00:00", "level": "INFO", "logger": "celery.apps.worker", "msg": "celery@6a031844351f ready."}
```

### Containers run as non-root

Command: `docker compose exec <svc> id`

```text
backend: uid=1000(app) gid=1000(app) groups=1000(app)
worker: uid=1000(app) gid=1000(app) groups=1000(app)
frontend: uid=1000(node) gid=1000(node) groups=1000(node)
```

### Bind-mounted storage writable by container user (macOS)

Command: `touch /app/storage/uploads/.write-test inside backend`

```text
-rw-r--r-- 1 1000 1000 0 Dec 14  2026 /app/storage/uploads/.write-test
```

### Image sizes

Command: `docker image ls`

```text
docintel-backend:dev 2.34GB
docintel-frontend:local 290MB
docintel-backend:local 2.3GB
pgvector/pgvector:0.8.1-pg17-bookworm 646MB
valkey/valkey:8.1.4-alpine3.22 70.1MB
```

## HTTP checks

### Liveness

Command: `curl -i http://127.0.0.1:8000/health`

```text
HTTP/1.1 200 OK
date: Mon, 14 Dec 2026 07:49:56 GMT
content-length: 15
content-type: application/json
vary: Origin
x-request-id: f64d8e67e71f47e9b7472cc0dc4343c4
x-content-type-options: nosniff
x-frame-options: DENY
referrer-policy: no-referrer
content-security-policy: default-src 'none'; frame-ancestors 'none'

{"status":"ok"}```

### Readiness

Command: `curl -i http://127.0.0.1:8000/ready`

```text
HTTP/1.1 200 OK
date: Mon, 14 Dec 2026 07:49:56 GMT
content-length: 89
content-type: application/json
vary: Origin
x-request-id: 1d3ed38221a240a9b8eb56fe9445037f
x-content-type-options: nosniff
x-frame-options: DENY
referrer-policy: no-referrer
content-security-policy: default-src 'none'; frame-ancestors 'none'

{"status":"ready","checks":{"database":"ok","pgvector":"ok","queue":"ok","storage":"ok"}}```

### Swagger UI

Command: `curl -o /dev/null -w '%{http_code}' http://127.0.0.1:8000/docs`

```text
200
```

### Frontend routes (status codes)

Command: `curl ... http://127.0.0.1:3000/<route>`

```text
200
/documents 200
/upload 200
/queue 200
/documents/abc 200
/review 200
/verification 200
/search 200
/history 200
```

## Frontend checks (host, Node 25.2.0)

### Lint

Command: `npm run lint`

```text

> frontend@0.1.0 lint
> eslint

exit=0
```

### Type check

Command: `npm run typecheck`

```text

> frontend@0.1.0 typecheck
> next typegen && tsc --noEmit

Generating route types...
✓ Types generated successfully
exit=0
```

### Generated API types are current

Command: `npm run check:api`

```text

> frontend@0.1.0 check:api
> openapi-typescript openapi.json -o .api-check.d.ts && diff -q src/lib/api/schema.d.ts .api-check.d.ts && rm .api-check.d.ts && echo 'API types up to date'

✨ openapi-typescript 7.13.0
🚀 openapi.json → .api-check.d.ts [28.3ms]
API types up to date
exit=0
```

### Production build (tail)

Command: `npm run build`

```text
  Generating static pages using 7 workers (3/12) 
  Generating static pages using 7 workers (6/12) 
  Generating static pages using 7 workers (9/12) 
✓ Generating static pages using 7 workers (12/12) in 345ms
  Finalizing page optimization ...

Route (app)
┌ ○ /
├ ○ /_not-found
├ ○ /documents
├   /documents/[id]
│ └ ◐ /documents/[id]
├ ○ /history
├ ○ /queue
├ ○ /review
├ ○ /search
├ ○ /upload
└ ○ /verification


○  (Static)             prerendered as static content
◐  (Partial Prerender)  prerendered as static HTML with dynamic server-streamed content

exit=0
```

## Dependency checks inside the Linux arm64 image

### Imports, PyMuPDF, RapidOCR (x2), embeddings (x2: download, then cache); RapidOCR INFO log lines omitted

Command: `docker compose run --rm --no-deps worker python spike.py <check>`

```text
{"imports": {"fastapi": "0.168.0", "pydantic": "2.14.4", "pydantic_settings": "2.16.4", "sqlalchemy": "2.1.10", "alembic": "1.20.1", "celery": "5.6.3", "redis": "8.2.0", "groq": "1.7.0", "pgvector": "ok", "psycopg": "3.3.10", "pandas": "3.1.2", "openpyxl": "3.1.5", "xlrd": "2.0.2", "PIL": "13.0.0", "cv2": "5.1.0", "charset_normalizer": "3.5.3", "rapidfuzz": "3.14.7", "torch": "2.15.0+cpu", "numpy": "2.4.6"}}
imports wall_s=9.9 maxrss_mb=362
{"pymupdf": {"version": "2.2", "pages": 3, "text_ok": true, "sample": "Invoice INV-001 Total 110.00 USD"}}
pymupdf wall_s=1.0 maxrss_mb=143
{"ocr_rapid": {"texts": ["INVOICE INV-001", "Subtotal 100.00", "Tax 10.00", "Total 110.00 USD"], "mean_conf": 0.9970475, "lines_matched": [4, 4], "init_s": 1.04, "infer_s": 2.33}}
ocr_rapid wall_s=3.6 maxrss_mb=354
{"ocr_rapid": {"texts": ["INVOICE INV-001", "Subtotal 100.00", "Tax 10.00", "Total 110.00 USD"], "mean_conf": 0.9970475, "lines_matched": [4, 4], "init_s": 1.07, "infer_s": 1.6}}
ocr_rapid wall_s=2.8 maxrss_mb=355
{"embeddings": {"dim": 384, "load_s": 42.23, "encode_s": 0.615, "hf_home": "/models/huggingface"}}
embeddings wall_s=43.0 maxrss_mb=595
{"embeddings": {"dim": 384, "load_s": 13.53, "encode_s": 0.207, "hf_home": "/models/huggingface"}}
embeddings wall_s=13.8 maxrss_mb=574
72K	/models/huggingface
88M	/models/sentence-transformers
```

### PaddleOCR on Linux arm64 (paddle 3.2.2; 3.3.1 has no aarch64 wheel)

Command: `docker run --memory=3g python:3.11.14-slim-bookworm ... spike.py ocr_paddle`

```text
pip exit=0 install s=79

paddle 3.2.2
Error Message Summary:
FatalError: `Segmentation fault` is detected by the operating system.
Error Message Summary:
FatalError: `Segmentation fault` is detected by the operating system.
exit=0
Mon Dec 14 13:39:14 +06 2026
```

## Documentation

### Mermaid diagrams

Command: `npx @mermaid-js/mermaid-cli@12.2.0 -i <diagram>.mmd -o <diagram>.svg`

```text
architecture_1.mmd OK   216172 bytes
architecture_2.mmd OK   221972 bytes
architecture_3.mmd OK   215460 bytes
architecture_4.mmd OK   217448 bytes
architecture_5.mmd OK   210072 bytes
database_schema_1.mmd OK   605148 bytes
```

## Not run

- Groq checks: NOT VERIFIED: GROQ_API_KEY is not configured.
- Linux amd64 build: not run.
- Frontend tests: none yet (Phase 1 has no upload, correction or search flows).
