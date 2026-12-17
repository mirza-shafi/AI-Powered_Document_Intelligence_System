# Architecture

Status legend: **[built]** exists and is tested (Phases 1 to 5). Nothing in this document is still planned.

## System overview

A user uploads invoices as PDF, image, Excel or CSV files. The API stores each file and queues a job. A Celery worker extracts text page by page (digital text or OCR), finds invoice boundaries, and sends one invoice-level unit at a time to the LLM for structured extraction. Deterministic rules then validate the result. Results, errors, history and embeddings are stored in PostgreSQL. The web UI shows progress, results and validation errors, accepts corrections, and searches by keyword and meaning. Cross-verification compares invoices across two documents (PDF vs PDF, or PDF vs spreadsheet).

## 1. High-level architecture

```mermaid
flowchart LR
    U[Browser] -->|HTTP, NEXT_PUBLIC_API_URL| FE[Next.js frontend]
    U -->|REST JSON| API[FastAPI backend]
    API -->|SQLAlchemy| DB[(PostgreSQL 17 + pgvector)]
    API -->|enqueue| Q[(Valkey broker)]
    Q --> W[Celery worker]
    W --> DP[Document processing<br/>PyMuPDF, RapidOCR, pandas]
    DP --> EX[AI extraction<br/>Groq SDK]
    EX --> VA[Deterministic validation]
    VA --> DB
    W --> EM[Embeddings<br/>all-MiniLM-L6-v2]
    EM --> DB
    API --- FS[[./storage uploads]]
    W --- FS
    W --- MC[[model_cache volume]]
    EX -.->|HTTPS| GROQ[Groq API]
```

Built so far: all of the above. The frontend has the nine pages on live API data; the worker runs processing, extraction, validation and indexing; the API serves documents, invoices, corrections, jobs, history, stats, keyword and semantic search and cross-verification. Evaluation tooling lives outside the app in `scripts/` (dataset generator, end-to-end evaluation over the API, 1,000-page benchmark); results are in `evaluation_report.md`.

## Component responsibilities

| Component | Responsibility | Status |
|---|---|---|
| Frontend (`frontend/`) | 9 pages; all data from the API; types generated from OpenAPI | [built] |
| API (`backend/app/api`) | Thin routers: validate input, call services, return schemas | Health, readiness, documents, invoices, jobs, history, stats, search, verifications [built] |
| Services (`backend/app/services`) | Business logic: processing, extraction, validation, verification, search | Health, document processing, extraction, validation, jobs, corrections, verification, search [built] |
| Repositories (`backend/app/repositories`) | All DB access, parameterized via SQLAlchemy | Documents, pages, invoices, jobs, history, corrections, verification, search [built] |
| Workers (`backend/app/workers`) | Celery tasks, job state in the DB, retries, idempotency | `documents.process`, `jobs.recover` on a beat schedule [built] |
| PostgreSQL + pgvector | System of record, full-text and vector indexes | [built] |
| Valkey | Celery broker and result backend only, not a source of truth | [built] |
| `./storage` | Original uploaded files (bind mount) | [built] (mount and write check) |

## 2. Document processing workflow

```mermaid
flowchart TD
    A[Upload] --> B{Validate extension,<br/>MIME, magic bytes, size}
    B -->|invalid| R[Reject with error code]
    B -->|valid| C[SHA-256, store under generated path]
    C --> D[documents row + processing_jobs row: queued]
    D --> E{File type}
    E -->|PDF| F[Stream pages in batches]
    F --> G{Usable text layer?}
    G -->|yes| H[Digital text]
    G -->|no| I[Render page, preprocess, OCR]
    E -->|JPG / PNG / TIFF| I
    E -->|XLSX / XLS / CSV| J[Parse every sheet,<br/>keep sheet + row refs]
    H --> K[document_pages row per page]
    I --> K
    J --> K
    K --> L[Invoice boundary detection]
    L --> M[Extraction per invoice unit]
    M --> N[Validation]
    N --> O[Chunk + embed pages]
    O --> P{Any error-severity result?}
    P -->|yes| Q[requires_review]
    P -->|no| S[completed]
```

Status: upload, validation, storage, page extraction, OCR, boundary detection, extraction and the Celery task that runs them are [built] and tested. The final indexing stage (chunking and embeddings) is [built] (ADR-039).

The digital-vs-OCR decision per page (`services/document_processing/pdf.py`, ADR-020) uses letters and digits in the text layer, the share of broken-encoding characters, text-block coverage and image coverage. A page is digital when it has at least `PDF_MIN_TEXT_CHARS` usable characters and under 10% broken glyphs, unless it is image-dominated (images cover at least 50% of the page) with a thin text layer (under 200 characters and under 5% text coverage). Otherwise it is rendered at `OCR_RENDER_DPI`, preprocessed and OCRed. A scanned page that already has a real text layer keeps that text. [built]

Memory stays bounded on large PDFs: one page is loaded at a time, the file is reopened every `PDF_BATCH_SIZE` pages, MuPDF's cache is shrunk between batches, and pages are committed to the database in batches. [built; measured on a 1,000-page PDF: peak RSS 1,532 MB for the whole process, see `evaluation_report.md`]

## 3. Background job lifecycle

```mermaid
stateDiagram-v2
    [*] --> queued: upload or reprocess request
    queued --> processing: worker picks up job
    processing --> processing: stage done, progress and heartbeat updated
    processing --> completed: all stages ok
    processing --> requires_review: validation errors
    processing --> queued: retryable error, attempts < max
    processing --> failed: non-retryable error or attempts exhausted
    processing --> queued: stale heartbeat after restart (stuck-job recovery)
    failed --> queued: manual reprocess
    requires_review --> completed: corrections pass revalidation
    completed --> [*]
```

- Job state, progress and attempts live in `processing_jobs`, not in the broker. A worker starts a job only after an atomic `queued → processing` update, so a redelivered message never runs it twice. [built]
- A partial unique index on `idempotency_key` (document hash + stage) allows at most one queued or processing job per key, which blocks duplicate processing. [built]
- Tasks use `acks_late` and `reject_on_worker_lost`, so a worker crash re-delivers the message. [built: config]
- A sweep at worker start and every `JOB_STALE_AFTER_SECONDS / 3` (Celery beat inside the single worker) re-queues processing jobs whose `heartbeat_at` is older than `JOB_STALE_AFTER_SECONDS`, fails them with `STUCK_JOB` when no attempts are left, and re-sends queued jobs whose message was lost. [built]
- Every stage commit, a heartbeat after each LLM invoice unit, and the final status write are fenced on the job's attempt number; a worker whose job was re-queued stops without writing (ADR-059). [built]
- Each run has a soft time limit (`JOB_SOFT_TIME_LIMIT_SECONDS`, failure code `PROCESSING_TIMEOUT`, no retry) and a hard limit 10 minutes later; worker processes are recycled after 100 tasks or 2.5 GB resident memory. OCR renders and upscales stay within `MAX_IMAGE_PIXELS` (ADR-062). [built]
- Transient failures (database or queue outage, LLM rate limit, timeout or outage) re-queue the job until `JOB_MAX_ATTEMPTS`; the LLM cache means a retry only re-sends failed units. [built]

## 4. Extraction and validation workflow

```mermaid
flowchart TD
    A[Pages of one document] --> B[Boundary heuristics:<br/>invoice-number patterns, headers,<br/>Page x of y, supplier change, total lines]
    B --> C{Boundaries clear?}
    C -->|yes| D[Invoice units with page refs]
    C -->|ambiguous| E[LLM boundary fallback for that page group]
    E --> D
    D --> F{Source}
    F -->|spreadsheet| G[Header-synonym column mapping]
    G -->|mapping fails| H
    F -->|PDF / image| H[Groq call: delimited untrusted data block,<br/>schema-constrained output]
    H -.->|same input seen before| CA[(Valkey cache)]
    H --> I{Valid JSON for schema?}
    I -->|no, first time| J[One repair retry]
    J --> I
    I -->|no, again| K[Mark unit failed]
    I -->|yes| L[Pydantic model, missing fields = null]
    L --> GR[Grounding: values not printed in<br/>the source text become null + review]
    G -->|mapped| L2[Typed invoice with sheet + row refs]
    GR --> M
    L2 --> M
    M[Decimal rules: required fields, numerics, dates,<br/>qty x price, line sum vs subtotal,<br/>subtotal + tax vs total, currency, duplicates]
    M --> N[validation_errors rows + requires_review flag]
```

**AI extraction boundary.** The LLM only turns one invoice unit's text into a schema-shaped JSON object. It never decides validity, never sees a whole document, and its output is validated by Pydantic before anything is stored. Document text is untrusted: it goes in a delimited data block whose tags cannot be closed from inside, and the system prompt says to ignore instructions inside it. A deterministic grounding step then nulls any value that is not printed in the source text. Grounding cannot catch a value that the injected text itself prints. Boundary detection, extraction, caching, grounding and validation rules are [built].

**Validation boundary.** All checks are pure Python on `Decimal` values, with no LLM, so results are reproducible and unit-testable. Results are replaced as a set on each run and stored with rule code, severity, field, expected and actual. [built]

## 5. Cross-verification (PDF-to-PDF and PDF-to-Excel)

```mermaid
flowchart TD
    A[Pick left document and right document] --> B[verification_runs row with config snapshot]
    B --> C[Load invoices of both sides]
    C --> D[Detect duplicates within each side]
    D --> E[Score candidate pairs]
    E --> F["score = 0.5 invoice number exact<br/>+ 0.2 supplier fuzzy<br/>+ 0.1 date within N days<br/>+ 0.2 total within tolerance"]
    F --> G{score}
    G -->|>= auto-match threshold| H[matched]
    G -->|between review and auto-match| I[needs_review]
    G -->|below review threshold| J[unmatched]
    H --> K[Field-level discrepancies]
    I --> K
    K --> L[verification_results rows with<br/>left/right source refs: page or sheet+row]
    J --> L
```

PDF-to-PDF uses the same matching with both sides from PDFs and reports duplicates, matches, missing-in-A/B and field discrepancies. Weights and thresholds come from env and are validated at startup (weights must sum to 1). Candidate pairs are assigned greedily, best score first, each invoice once (ADR-035). The run happens inside the request and stores snapshots of both invoices, so later corrections do not rewrite an old result (ADR-036). [built]

## Document lifecycle

`queued → processing → completed | requires_review | failed`, stored in `documents.status` with every transition appended to `processing_history`. A re-upload of identical bytes gets a new row with `duplicate_of_document_id` pointing at the first upload. Reprocessing creates a new job; pages and invoices for that document are replaced. Completed documents and documents with corrections need `force=true` (ADR-032). [built]

## Persistence

PostgreSQL is the system of record (see `database_schema.md`). Valkey holds only queue messages and short-lived task results (1 hour expiry). Uploaded files live in `./storage`. Model weights live in the `model_cache` volume.

## Keyword and semantic search

- **Keyword.** Filters on invoice number, supplier, customer, document name, date range, status and currency, using B-tree indexes. Full-text search on `document_pages.text_search` (generated `tsvector`, GIN index, `simple` configuration so invoice numbers match exactly). Highlights come back as `{text, highlight}` parts, never HTML (ADR-041). [built]
- **Semantic.** Pages are split into overlapping chunks (800 characters, 150 overlap, cut at whitespace), embedded locally on CPU (384 dimensions, normalized), and stored in `document_embeddings` with an HNSW cosine index. Queries return chunks with document and page refs and a score. Access goes through a `VectorStore` interface with pgvector as the only implementation (ADR-040). The API loads the model in the background at start (ADR-042). [built]

## Error and retry strategy

- API errors use one schema: `{"error": {"code", "message", "request_id", "details?"}}`. No stack traces, SQL or paths reach the client; they go to the JSON server log with the request id. [built]
- Workers use bounded retries with exponential backoff and jitter. Groq 429 responses respect `retry-after`; a reset longer than `LLM_MAX_BACKOFF_SECONDS` (for example a spent daily quota) fails fast. The provider also waits when the last `x-ratelimit-remaining-tokens` shows the next request would not fit the token window. Malformed JSON gets one repair retry. Non-retryable errors (corrupt file, password-protected file) fail fast with a specific error code. [built]

## Frontend

Next.js App Router with client components that call the API from the browser (`NEXT_PUBLIC_API_URL`, baked in at build time). Types come from the generated OpenAPI schema. Progress is polled from the status endpoints until a final state. Filters, pages, tabs and selections are kept in the URL. Status is never shown by color alone: every badge has an icon and a label. Document text is always rendered as text. See ADR-043 and ADR-044. [built]

## Manual correction workflow

The user edits fields or line items. The API applies the change with an optimistic version check (`invoices.version`), writes one `correction_history` row per changed field, re-runs validation, and updates `requires_review`. [built]

## Security boundaries

- Secrets only from env or the gitignored `.env`. `GROQ_API_KEY` is passed only to backend and worker and held as `SecretStr`. [built]
- CORS is an explicit allowlist from env; `*` is rejected at startup. [built]
- Security headers (`nosniff`, `DENY` framing, a restrictive CSP on JSON responses) on the API; `nosniff` and framing headers on the frontend. [built]
- DB and Valkey sit on an internal network with no published ports. API and frontend ports bind to 127.0.0.1 by default. [built]
- Containers run as non-root (`app` UID 1000, `node`). [built]
- Upload validation (extension, declared MIME, magic bytes, size while streaming, zip-bomb and decompression-bomb limits, filename sanitizing, generated paths, `O_EXCL` writes, mode 0640) [built]. Uploads without `Content-Length`, or larger than the per-request limit, are refused before the body is read. [built]
- Prompt-injection defenses: data-block delimiters that cannot be closed from inside, untrusted-data system prompt, strict output schema, grounding check. [built]
- Out of scope: authentication, RBAC, multi-tenancy (known limitation).

## Scalability

- API and worker are stateless; workers scale horizontally (`--concurrency` and more replicas), and the DB-backed idempotency key prevents double processing.
- PDFs are processed page by page in configurable batches, so memory does not grow with page count.
- The LLM free tier is the throughput ceiling. The result cache and rate-limit handling keep throughput steady but do not raise the ceiling.
- Limits of this design: single Postgres instance and local file storage, so it is single-host.
