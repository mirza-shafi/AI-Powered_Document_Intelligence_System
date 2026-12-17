# Document Intelligence

Extracts invoice data from PDFs, scans, images, Excel and CSV files, checks the arithmetic, flags records for review, cross-checks PDFs against other PDFs and spreadsheets, and makes everything searchable through a REST API and a web UI.

Built for a 5-day AI Engineer assessment. **Current status: complete (Phases 1 to 5 and a final audit).** Documents are uploaded in the web UI or over HTTP and processed by the Celery worker: text extraction, invoice extraction with Groq, validation and a search index. People can review and correct invoices, search by keyword or meaning, and match invoices between two documents. A seeded synthetic dataset measures accuracy end to end, and a 1,000-page benchmark measures time and memory. See [Current status](#current-status), [docs/evaluation_report.md](docs/evaluation_report.md) and the final audit in [docs/final_audit.md](docs/final_audit.md). The assessment brief itself is not in the repository (it is kept outside it on purpose); there is no `docs/assessment.pdf`.

## Stack

| Layer | Choice |
|---|---|
| API | Python 3.11, FastAPI, Pydantic v2, SQLAlchemy 2, Alembic |
| Worker | Celery 5 on Valkey 8 |
| Database | PostgreSQL 17 + pgvector 0.8 (full-text GIN + HNSW vector index) |
| Processing | PyMuPDF, RapidOCR (ONNX Runtime), pandas, openpyxl, xlrd, OpenCV |
| AI | Groq free tier (`openai/gpt-oss-120b`) for extraction; local `all-MiniLM-L6-v2` embeddings |
| Frontend | Next.js 16 (App Router), TypeScript, Tailwind 4, shadcn/ui, Lucide |
| Runtime | Docker Compose; CPU only |

Why each was chosen: [docs/decisions.md](docs/decisions.md).

## Architecture

```text
Browser ──> Next.js (3000)
Browser ──> FastAPI (8000) ──> PostgreSQL + pgvector
                         └──> Valkey ──> Celery worker ──> OCR / parsing ──> Groq ──> validation ──> PostgreSQL
           ./storage (uploads) shared by API and worker · model_cache volume for model weights
```

Diagrams and data flow: [docs/architecture.md](docs/architecture.md). Tables: [docs/database_schema.md](docs/database_schema.md).

## Prerequisites

- Docker Desktop (or Docker Engine) with Compose v2, at least 4 GB of memory for the VM
- About 4 GB of disk for images
- Optional, for frontend work outside Docker: Node 22+

Tested on macOS (Apple Silicon) with Docker's Linux arm64 VM. For Linux amd64, the backend image builds and its 240 unit tests pass under emulation on the same Mac; the full stack has not been run on an amd64 host.

## Setup

```bash
cp .env.example .env
```

Edit `.env`:

- `POSTGRES_PASSWORD`: any URL-safe value (letters, digits, `-_.`). It is placed inside the database URL.
- **Linux only:** set `APP_UID` and `APP_GID` to the output of `id -u` and `id -g`. The containers run as a non-root user with that UID, which must be able to write to `./storage`. On macOS the defaults (1000) work, because Docker Desktop maps bind-mount ownership to your user.
- `GROQ_API_KEY`: see below. Without it, everything except LLM extraction works, and the Groq tests are skipped.

### Groq API key

1. Create a free key at console.groq.com. Do not enable billing.
2. Put it in `.env` as `GROQ_API_KEY=...`. `.env` is gitignored; never commit the key or paste it into docs or logs.
3. Only the backend and worker containers receive it.
4. Check it (prints model availability, a structured-output test and `x-ratelimit-*` headers, never the key):

   ```bash
   docker compose run --rm --no-deps -T -v ./scripts:/app/scripts -e PYTHONPATH=/app \
     backend python scripts/verify_groq.py
   ```

The free tier observed here allows 1,000 requests per day and 8,000 tokens per minute for `openai/gpt-oss-120b`. One invoice call uses about 2,000 tokens, so expect roughly 3 to 4 invoices per minute. The client waits for the token window rather than failing.

## Run the stack

```bash
docker compose up -d --build
docker compose ps
```

`up` starts PostgreSQL and Valkey, runs the one-shot `migrate` service (`alembic upgrade head`), then starts the API, worker and frontend once their dependencies are healthy. Expected: `migrate` exited (0); `db`, `valkey`, `backend`, `worker`, `frontend` healthy.

| URL | What |
|---|---|
| http://localhost:3000 | Web UI |
| http://localhost:8000/docs | Swagger UI |
| http://localhost:8000/health | Liveness |
| http://localhost:8000/ready | Readiness: database, pgvector, queue, storage |

Ports bind to `127.0.0.1` by default; change `BIND_HOST`, `BACKEND_PORT` and `FRONTEND_PORT` in `.env`. PostgreSQL and Valkey have no published ports.

Stop with `docker compose down`. Add `-v` only if you want to delete the database and model cache volumes (`docintel_pgdata`, `docintel_valkey_data`, `docintel_model_cache`).

## Migrations

Migrations run once at startup through the `migrate` service. To run them by hand:

```bash
docker compose run --rm migrate                                    # upgrade to head
docker compose run --rm --no-deps migrate alembic current          # show revision
```

Schema changes go through Alembic only (no `create_all()`).

## Health check

```bash
curl -s http://localhost:8000/health    # {"status":"ok"}
curl -s http://localhost:8000/ready     # {"status":"ready","checks":{"database":"ok","pgvector":"ok","queue":"ok","storage":"ok"}}
```

`/ready` returns 503 with the failing check marked `fail` if a dependency is down or `./storage` is not writable.

## Try the API

Upload a file, then poll its status and read the extracted invoices (synthetic data only):

```bash
printf 'Invoice No,Date,Supplier,Customer,Subtotal,Tax,Total,Currency\nDEMO-1,2026-01-15,Northwind Paper Co,Example Retail,100.00,10.00,110.00,USD\n' > demo.csv
curl -s -F "files=@demo.csv;type=text/csv" http://localhost:8000/api/v1/documents   # note items[0].document_id
curl -s http://localhost:8000/api/v1/documents/<document_id>/status                 # status, progress_pct, stage
curl -s http://localhost:8000/api/v1/documents/<document_id>/invoices
```

Search and cross-verify (after a PDF and a spreadsheet have finished processing):

```bash
curl -s "http://localhost:8000/api/v1/search/text?q=freight"
curl -s "http://localhost:8000/api/v1/search/invoices?supplier=northwind&date_from=2026-01-01"
curl -s "http://localhost:8000/api/v1/search/semantic?q=office+paper+supplies&k=5"
curl -s -X POST http://localhost:8000/api/v1/verifications \
  -H 'Content-Type: application/json' \
  -d '{"left_document_id":"<pdf_id>","right_document_id":"<spreadsheet_id>"}'
```

The same flows are in the web UI at `http://localhost:3000`: upload, queue, documents, review and correction, cross-verification, search and history.

Every endpoint is listed in Swagger at `http://localhost:8000/docs` and described in [docs/api_documentation.md](docs/api_documentation.md).

## Tests

Backend tests run inside the dev image, on the Compose network, against the real PostgreSQL, Valkey and worker:

```bash
docker compose up -d
docker compose --profile test run --rm tests pytest -v            # all
docker compose --profile test run --rm tests pytest -v -m unit    # mocked, no services
docker compose --profile test run --rm tests pytest -v -m e2e     # real services
```

The tests are copied into the dev image, so rebuild it after changing code: `docker compose --profile test build tests`.

`e2e` tests that call Groq (`tests/e2e/test_groq_extraction.py`) send a few small synthetic invoices and are skipped when `GROQ_API_KEY` is empty. Processing e2e tests use a throwaway migrated database and a temporary upload folder.

The migration tests create a throwaway database (`docintel_test_<random>`), run upgrade, downgrade and re-upgrade there, and drop it. The application database is never migrated down.

Frontend checks:

```bash
cd frontend
npm ci
npm run lint
npm run typecheck
npm run check:api     # generated API types match frontend/openapi.json
npm run build
npm test              # upload, correction and search flows (Vitest, jsdom; API calls stubbed)
```

The frontend tests run without the backend. They stub `fetch` and check what the UI sends and shows.

Browser interaction check against the running stack (Playwright is not a project dependency; install it in a scratch folder). It uploads three synthetic files, runs one verification and saves then reverts one correction, so run it on a local database only:

```bash
mkdir -p /tmp/uicheck && (cd /tmp/uicheck && npm i playwright && npx playwright install chromium)
NODE_PATH=/tmp/uicheck/node_modules node scripts/ui_interaction_check.js datasets/generated
```

A second, read-only check covers the overview charts against `/api/v1/stats`, the collapsed sidebar rail, the first-load screen, skeletons and busy buttons. It slows or fails responses inside the test browser only:

```bash
NODE_PATH=/tmp/uicheck/node_modules node scripts/ui_refinement_check.js
```

Every control and its status: [docs/frontend-interaction-audit.md](docs/frontend-interaction-audit.md).

Evaluation-code tests (scoring formulas and the dataset generator) live in `scripts/tests/`, which is not part of the image, so mount it:

```bash
docker compose --profile test run --rm -v ./scripts:/app/scripts tests pytest -q scripts/tests
```

Latest results: [docs/test_results.md](docs/test_results.md).

## API types

Frontend types are generated from the backend's OpenAPI schema, never written by hand. After changing an API schema:

```bash
docker compose build migrate
docker compose run --rm --no-deps -T -e PYTHONPATH=/app \
  -v ./scripts:/scripts:ro -v ./frontend:/out migrate \
  python /scripts/export_openapi.py /out/openapi.json
cd frontend && npm run gen:api
```

## Frontend API URL

`NEXT_PUBLIC_API_URL` is inlined into the browser bundle at **build** time (a Docker build arg), so changing it needs `docker compose build frontend`. It is the URL the **browser** uses, so it must be reachable from your machine (`http://localhost:8000`), not the container name `http://backend:8000`, which only resolves inside the Compose network.

## Dataset and evaluation

Everything is synthetic and generated from a seed; the generated files are gitignored.

```bash
docker compose up -d

# 1. generate the labelled set (27 files, 51 invoices) and the 1,000-page PDF
docker compose --profile test run --rm -v ./scripts:/app/scripts -v ./datasets:/app/datasets \
  tests python scripts/generate_dataset.py --benchmark-pages 1000

# 2. evaluate the running stack end to end (needs GROQ_API_KEY and an empty database;
#    used 51 Groq requests in the recorded run; deletes what it uploaded when done)
docker compose --profile test run --rm -v ./scripts:/app/scripts -v ./datasets:/app/datasets \
  -v ./docs:/app/docs tests python scripts/evaluate.py --out docs/evaluation/results.json

# 3. 1,000-page benchmark on a throwaway database (about 11 minutes here; --llm-units 0 skips Groq)
docker compose --profile test run --rm -v ./scripts:/app/scripts -v ./datasets:/app/datasets \
  -v ./docs:/app/docs tests python scripts/benchmark_large_pdf.py --pages 1000 --llm-units 15 \
  --out docs/evaluation/benchmark_1000.json
```

Latest results (2026-12-14): field accuracy 0.9975, line-item F1 1.0, validation precision 0.778 and recall 1.0, cross-verification 19 of 19, document success rate 0.963. The 1,000-page PDF took 656.7 s without the LLM (0.657 s per page, mostly OCR of 128 scanned pages) with a peak of 1,532 MB. Formulas, details and limits: [docs/evaluation_report.md](docs/evaluation_report.md).

## Current status

| Area | State |
|---|---|
| Compose stack, health and readiness, JSON logs, error schema | Working, tested |
| Database schema (11 tables), migration, full-text and vector indexes | Working, tested (including downgrade) |
| Frontend: Cottage navy and orange design, sidebar that collapses to a 64 px icon rail, overview with status donut and extraction-method chart, loading skeletons and busy buttons, 9 pages plus a user guide on live API data, generated API types | Working; lint, type check, build and flow tests pass. `scripts/ui_interaction_check.js` passed 25 of 25 checks and `scripts/ui_refinement_check.js` 40 of 40 against the live stack (see [docs/test_results.md](docs/test_results.md) and [docs/frontend-interaction-audit.md](docs/frontend-interaction-audit.md)) |
| Upload (multi-file) with validation and storage (extension, MIME, magic bytes, size, safe paths, SHA-256) | Working, tested |
| Text extraction: digital PDF, per-page OCR decision, image preprocessing + RapidOCR, multi-frame TIFF, XLSX/XLS/CSV | Working, tested |
| Invoice boundaries, Groq structured extraction, grounding, cache, spreadsheet column mapping | Working, tested (including real Groq calls) |
| Groq | Verified: `openai/gpt-oss-120b` available, strict `json_schema` works. Free-tier status not confirmable via the API |
| Background jobs: states, progress, retries, stuck-job recovery, reprocess | Working, tested (including a live run through the worker) |
| Validation rules, duplicate detection, manual correction with history and revalidation | Working, tested |
| REST API: documents, invoices, validation errors, history, jobs, stats | Working, tested; see [docs/api_documentation.md](docs/api_documentation.md) |
| Cross-verification (PDF to PDF, PDF to spreadsheet) with weighted scores, review band, duplicates, discrepancies and source refs | Working, tested (including a live run) |
| Keyword search (full-text with highlights, invoice filters) and semantic search (local MiniLM, pgvector) | Working, tested (including the real model) |
| Dataset, evaluation, 1,000-page benchmark | Run; results in [docs/evaluation_report.md](docs/evaluation_report.md) |

Requirement-by-requirement status: [docs/traceability.md](docs/traceability.md). Environment and dependency checks: [docs/environment_report.md](docs/environment_report.md).

## Known limitations

- No authentication, roles or multi-tenancy (out of scope by design).
- OCR engine is RapidOCR. PaddleOCR crashed on Linux arm64 and has no current aarch64 wheel; see ADR-003.
- Single host: local file storage and one PostgreSQL instance.
- The Groq free tier limits extraction throughput (about 3 to 4 invoices per minute).
- Accuracy is measured on synthetic invoices (three layouts); real invoices will score lower. OCR and boundary rules have only been tested on synthetic documents.
- OCR is the slow step: about 4.9 s per scanned page on this machine (128 scanned pages took 621 s of the 1,000-page run).
- The Groq token-window state is kept per job and per worker process, so parallel jobs still get some 429s (10 in the evaluation run, all recovered).
- Linux amd64 is only checked by building the backend image and running its unit tests under emulation; the full stack has not run on an amd64 host.
- The UI was checked in a headless Chromium (every page, uploads, viewer controls, review, verification, search, six screen widths), not by a person; no screen-reader or cross-browser testing.
- The API has no delete, job cancel, sorting or date-range filters, so the UI does not offer them. Notifications are built from processing history, and their read state is kept per browser.
- A few colours in the required Cottage palette are just under the WCAG AA contrast ratio (white on the primary orange is 4.45:1); see ADR-050.
- The overview has no date range or trend charts (the API has no time-series statistics), and validation findings cannot open Review filtered by rule (no such filter in the API).
- Progress is polled (every 2 to 3 seconds while work is running, paused while the tab is hidden), not pushed.
- Cross-verification holds both sides in memory; each side is limited to 2,000 invoices by default.
- After an API restart the embedding model loads in the background (about 28 s here); semantic queries in that window wait for it.
- The backend image is about 2.3 GB, mostly PyTorch and ONNX Runtime (CPU builds).
- Open items from the code audit: downloads are buffered in browser memory; two workers processing copies of the same invoice at the same moment can miss each other's duplicate; grounding checks that a value is printed somewhere in the unit, not next to its label; a sheet the column mapper cannot read goes to the LLM in one call; all sheets of a workbook are kept in memory until the invoice stage; correction history kept from before a forced reprocess is stored but not listed by any endpoint.
- The evaluation and the 1,000-page benchmark were last run on 2026-12-14, before the audit fixes (stricter review flags, optimal matching); they were not re-run.

## AI assistance

Parts of this project were written with an AI coding assistant. See [docs/ai_disclosure.md](docs/ai_disclosure.md) and [docs/ai_prompts.md](docs/ai_prompts.md).
