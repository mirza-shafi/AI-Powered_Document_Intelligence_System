# Decision records

Each record lists the context, the choice, what else was considered, the trade-offs and how far the choice has been verified. "Verified" means a command was run in this repo and its output observed (see `test_results.md` and `environment_report.md`).

Index: [ADR-001](#adr-001-python-fastapi-backend) · [002](#adr-002-groq-free-tier-llm) · [003](#adr-003-ocr-engine-rapidocr-default) · [004](#adr-004-pymupdf-for-pdfs) · [005](#adr-005-deterministic-validation) · [006](#adr-006-postgresql--pgvector) · [007](#adr-007-local-embeddings) · [008](#adr-008-celery--valkey) · [009](#adr-009-local-filesystem-storage-bind-mount) · [010](#adr-010-docker-compose) · [011](#adr-011-page-level-and-invoice-level-processing) · [012](#adr-012-direct-sdk-no-langchainlanggraph) · [013](#adr-013-semantic-search-without-rag-generation) · [014](#adr-014-free-tier-rate-limit-handling) · [015](#adr-015-macos-arm64--docker-compatibility) · [016](#adr-016-schema-conventions) · [017](#adr-017-one-shot-migration-service) · [018](#adr-018-frontend-shell-and-generated-api-types) · [019](#adr-019-upload-validation-and-storage) · [020](#adr-020-per-page-digital-vs-ocr-heuristic) · [021](#adr-021-image-preprocessing) · [022](#adr-022-spreadsheet-parsing-without-dataframes) · [023](#adr-023-deterministic-invoice-boundaries-llm-only-for-ambiguous-groups) · [024](#adr-024-structured-extraction-contract-and-grounding) · [025](#adr-025-spreadsheet-column-mapping-before-the-llm) · [026](#adr-026-prompt-injection-defenses) · [027](#adr-027-job-state-in-postgresql-one-active-job-per-document) · [028](#adr-028-bounded-retries-and-stuck-job-recovery) · [029](#adr-029-validation-rules-and-severities) · [030](#adr-030-duplicate-policy) · [031](#adr-031-corrections-with-optimistic-locking) · [032](#adr-032-reprocess-requires-force-for-completed-or-corrected-documents) · [033](#adr-033-upload-size-guard-and-per-file-limits) · [034](#adr-034-original-file-preview-headers-and-uppercase-error-codes) · [035](#adr-035-cross-verification-scoring-and-one-to-one-assignment) · [036](#adr-036-verification-runs-synchronously-with-frozen-source-references) · [037](#adr-037-duplicate-check-compares-invoices-of-the-same-source-kind) · [038](#adr-038-repeated-invoice-numbers-in-a-spreadsheet-are-separate-records) · [039](#adr-039-indexing-is-the-last-pipeline-stage-and-does-not-fail-the-document) · [040](#adr-040-vectorstore-interface-over-pgvector) · [041](#adr-041-keyword-highlights-are-returned-as-structured-segments) · [042](#adr-042-embedding-model-loads-in-the-background-at-api-start) · [043](#adr-043-frontend-data-fetching-and-url-state) · [044](#adr-044-correction-form-sends-only-what-changed) · [045](#adr-045-frontend-test-tool-versions) · [046](#adr-046-seeded-synthetic-evaluation-dataset) · [047](#adr-047-end-to-end-evaluation-over-the-http-api) · [048](#adr-048-large-document-benchmark-on-a-disposable-database) · [049](#adr-049-repaired-pdfs-are-processed-and-sent-to-review) · [A](#assumptions) · [P1](#phase-1-process-notes) · [P2](#phase-2-process-notes) · [P3](#phase-3-process-notes) · [P4](#phase-4-process-notes) · [P5](#phase-5-process-notes) · [Wrap-up](#final-wrap-up-process-notes)

---

## ADR-001 Python FastAPI backend

- **Context.** The brief suggests Node.js/NestJS but allows alternatives. OCR, PDF parsing, spreadsheet parsing and embeddings are all Python libraries.
- **Choice.** FastAPI on Python 3.11, Pydantic v2, SQLAlchemy 2.x, Alembic.
- **Alternatives.** NestJS with Python worker microservices; Django REST.
- **Reason.** One language for API, workers and processing; no cross-process bridge for every OCR or embedding call. Pydantic models double as the LLM output schema and the OpenAPI contract.
- **Trade-offs.** Two languages in the repo (Python backend, TypeScript frontend). Python CPU work needs worker processes, not threads.
- **Limitations.** None specific to Phase 1.
- **Verification.** Verified: app factory, `/health`, `/ready` and OpenAPI run in the container; 28 tests pass.

## ADR-002 Groq free-tier LLM

- **Context.** The brief requires an LLM API; the project rules forbid paid APIs and billing.
- **Choice.** Groq official Python SDK (`groq==1.7.0`), default model `openai/gpt-oss-120b`, behind an `LLMProvider` interface (Phase 2). Model, timeout and retry limits come from env vars.
- **Alternatives.** OpenAI / Anthropic paid APIs; a local model via Ollama (too slow on 8 GB CPU-only hardware for invoice-level calls).
- **Reason.** Free tier, OpenAI-compatible structured output, fast inference.
- **Trade-offs.** Free-tier rate limits cap throughput (see ADR-014). Vendor dependency.
- **Limitations.** Free-tier quotas can change without notice and cannot be confirmed from an API call.
- **Verification.** Phase 1: not verified (no key). Phase 2 (2026-12-14): verified. `openai/gpt-oss-120b` is listed; strict `json_schema` works, including the full extraction schema; the synthetic INV-001 extraction matched all expected values. Free-tier status is **not confirmed**: the `x-ratelimit-*` limits (1,000 requests, 8,000 tokens) are consistent with a free tier, but billing status is only visible in the Groq console. JSON mode plus Pydantic remains available as `LLM_STRUCTURED_MODE=json_object`. Details: `environment_report.md` section 7.

## ADR-003 OCR engine: RapidOCR default

- **Context.** The rules name PaddleOCR as default with RapidOCR or Tesseract as fallback, and require switching if PaddleOCR cannot install or run reliably.
- **Choice.** **RapidOCR 3.10.1 on ONNX Runtime 1.32.0** is the default and the only OCR engine in `requirements.txt`. Fallback: Tesseract (system package), not installed. Engines sit behind the `OcrEngine` interface (`backend/app/services/document_processing/ocr.py`).
- **Alternatives tested.** PaddleOCR 3.8.0 with paddlepaddle 3.3.1 (macOS) / 3.2.2 (Linux).
- **Observed results** (synthetic 900x360 image, 4 known lines):

  | Engine | Platform | Install | Lines read | Mean conf. | Warm init + infer | Peak RSS |
  |---|---|---|---|---|---|---|
  | PaddleOCR 3.8.0 / paddle 3.3.1 | macOS arm64 | OK | 4/4 | 0.9998 | 6.7 s + 2.2 s | 1,042 MB |
  | RapidOCR 3.10.1 | macOS arm64 | OK | 4/4 | 0.9907 | 0.7 s + 0.6 s | 463 MB |
  | PaddleOCR / paddle 3.3.1 | Linux arm64 | **No wheel on PyPI** (newest aarch64 wheel is 3.2.2) | n/a | n/a | n/a | n/a |
  | PaddleOCR 3.8.0 / paddle 3.2.2 | Linux arm64 | OK (79 s) | **Segmentation fault**, 2 of 2 runs | n/a | n/a | n/a |
  | RapidOCR 3.10.1 (in app image) | Linux arm64 | OK | 4/4 | 0.9970 | 1.0 s + 1.6 s | 355 MB |

- **Reason.** PaddleOCR could not run on the Docker target. It would also need different paddle versions per platform and about 2x the memory, on a Docker VM with 3.8 GB. RapidOCR runs the same PP-OCR model family through ONNX Runtime, works on both platforms, ships its models inside the wheel (no download at runtime) and pulls in only `opencv-python-headless`.
- **Trade-offs.** Slightly lower confidence than Paddle on the synthetic image (0.991–0.997 vs 0.9998). Paddle's newer document pipelines (layout, unwarping) are not available.
- **Limitations.** Tested on one clean synthetic image only; scanned, skewed and noisy pages are evaluated in later phases. Linux amd64 not tested. (Wrap-up: the backend dev image builds for linux/amd64 and its 240 unit tests pass under emulation on an arm64 Mac; the full stack has not run on an amd64 host.)
- **Verification.** Verified on macOS arm64 (temp venv) and Linux arm64 (`docintel-backend:local` image). PaddleOCR was given about 10 minutes of the 20-minute timebox; the segfault ended the attempt and the fallback was taken.

## ADR-004 PyMuPDF for PDFs

- **Context.** Digital-text extraction for PDFs up to about 1,000 pages, with page rendering for OCR of scanned pages.
- **Choice.** PyMuPDF 2.2, one page at a time.
- **Alternatives.** pdfplumber / pdfminer.six (slower, no rendering); pypdf (weaker text layout); Poppler CLI tools (an extra system dependency).
- **Reason.** Fast text and image extraction, page rendering for OCR, and per-page access, which keeps memory bounded.
- **Trade-offs.** AGPL licence; acceptable for an assessment, but a commercial product would need a licence review.
- **Verification.** Verified: synthetic 3-page PDF, text extracted from every page, on macOS arm64 and in the Linux arm64 image.

## ADR-005 Deterministic validation

- **Context.** Validation results must be trustworthy and repeatable.
- **Choice.** Pure Python rules on `Decimal` values, with no LLM. Tolerance 0.01 and duplicate key = normalized supplier + normalized invoice number + total, both configurable.
- **Alternatives.** Asking the LLM to check its own arithmetic.
- **Reason.** Same input, same result; each rule can be unit-tested; no token cost.
- **Verification.** Design only (Phase 3). Config keys exist and are validated (`VALIDATION_ROUNDING_TOLERANCE`).

## ADR-006 PostgreSQL + pgvector

- **Context.** Metadata, extracted text, structured results, history and semantic search all need storage.
- **Choice.** PostgreSQL 17 with pgvector 0.8.1 (`pgvector/pgvector:0.8.1-pg17-bookworm`). Search sits behind a `VectorStore` interface; pgvector is the only implementation.
- **Alternatives.** Pinecone (paid, hosted); Qdrant or Chroma (another service to run, sync and back up); MongoDB (weaker relational integrity for invoices and line items).
- **Reason.** Free and local. One transactional store, so an invoice, its line items and its embeddings commit together. SQL joins combine vector similarity with metadata filters (supplier, date, status). HNSW is sufficient for about 10^3 to 10^5 chunks.
- **Trade-offs.** Vector search shares CPU and memory with OLTP queries. At much larger scale, a dedicated vector DB behind the same `VectorStore` interface is the swap path.
- **Verification.** Verified: extension 0.8.1 created by the migration; `vector(384)` column and HNSW index exist; a cosine-distance query runs in the migration test.

## ADR-007 Local embeddings

- **Choice.** `sentence-transformers/all-MiniLM-L6-v2` (384 dimensions) on CPU, with weights cached in the `model_cache` named volume.
- **Alternatives.** Hosted embedding APIs (paid, and would send document text off the machine); larger local models (slower on CPU).
- **Reason.** Free, offline after the first download, small (88 MB), fast enough on CPU.
- **Trade-offs.** English-centric; lower retrieval quality than larger models.
- **Verification.** Verified in the Linux arm64 image: dim = 384. The first run downloads and loads in 42 s; the second run uses the cache (13.5 s load) and does not re-download (`/models/sentence-transformers` = 88 MB).

## ADR-008 Celery + Valkey

- **Context.** The brief suggests Redis/BullMQ and requires background processing.
- **Choice.** Celery 5.6.3 with Valkey 8.1.4 as broker and result backend. JSON serialization only, `acks_late`, prefetch 1.
- **Alternatives.** BullMQ (Node only); RQ (fewer retry and routing controls); Dramatiq.
- **Reason.** Mature Python task queue with retries, time limits and acks-late. Valkey is the open-source (BSD) Redis fork and speaks the same protocol.
- **Trade-offs.** Celery configuration is large. Job state is kept in PostgreSQL (`processing_jobs`), not in the broker, so progress survives broker restarts.
- **Verification.** Verified: the worker connects to Valkey, and the `system.ping` task completes from the e2e test.

## ADR-009 Local filesystem storage (bind mount)

- **Choice.** Uploads go to `./storage` on the host, bind-mounted at `/app/storage` in the backend and worker. Files are stored under server-generated paths (Phase 2).
- **Alternatives.** A named volume; MinIO/S3 (an extra service).
- **Reason.** Decided by the project owner (Phase 1 review). Files are easy to inspect during the demo, and backend and worker see the same files.
- **Permissions.** Containers run as the non-root user `app`. Its UID/GID come from the `APP_UID`/`APP_GID` build args (default 1000).
  - macOS (Docker Desktop): bind-mount ownership is mapped to the host user, so the default works. Verified: the container wrote and removed a file in `/app/storage/uploads`; `/ready` reports `storage: ok`.
  - Linux: set `APP_UID=$(id -u)` and `APP_GID=$(id -g)` in `.env` and rebuild, so the container user owns the same UID as the host directory. **Not verified** (no Linux host available).
  - The readiness probe writes and deletes a temp file in the upload dir, so a permission problem shows up as `storage: fail` instead of a failed upload later.
- **Trade-offs.** Single host only; no replication.

## ADR-010 Docker Compose

- **Choice.** One `docker-compose.yml` with `name: docintel`, pinned images, health checks, a one-shot `migrate` service, an internal `data` network for db and Valkey, and published ports bound to `127.0.0.1` by default.
- **Reason.** A single-command local stack that a reviewer can run. The explicit project name avoids long default names derived from the repo folder.
- **Verification.** Verified: `config`, `build`, `up -d`, `ps` (5 healthy services, migrate exited 0).

## ADR-011 Page-level and invoice-level processing

- **Choice.** Text extraction and OCR run per page and are stored per page (`document_pages`). Invoice boundaries are detected with deterministic heuristics before any LLM call, and each LLM call gets one invoice-level unit with its page references.
- **Reason.** Bounded memory for 1,000-page PDFs, resumable progress, small LLM prompts, and source evidence per field.
- **Verification.** Schema supports it (pages, page ranges, sheet/row refs). Logic is Phase 2.

## ADR-012 Direct SDK, no LangChain/LangGraph

- **Choice.** Call the Groq SDK directly behind a small `LLMProvider` interface.
- **Reason.** One provider and one call pattern (a structured extraction). A framework adds dependencies and indirection without solving a problem here. Also excluded by the project rules.

## ADR-013 Semantic search without RAG generation

- **Choice.** Semantic search returns ranked chunks with document and page references and scores. No answer generation or chatbot.
- **Reason.** The brief asks for search, not Q&A. Excluded by the project rules.

## ADR-014 Free-tier rate-limit handling

- **Choice.** Bounded retries (`LLM_MAX_RETRIES`) with exponential backoff and full jitter. On 429, respect `retry-after` (falling back to the `x-ratelimit-reset-*` headers); if the wait exceeds `LLM_MAX_BACKOFF_SECONDS`, fail fast with `LLM_RATE_LIMITED` instead of blocking a worker. Before each request, wait if the last `x-ratelimit-remaining-tokens` shows the request would not fit the current token window. Timeouts, connection errors and 5xx are retried; other 4xx are not. The SDK's own retries are disabled so the counters are accurate. One repair retry for malformed or schema-invalid JSON. Results cached in Valkey by hash(prompt version + model + schema + whitespace-normalized messages), TTL `LLM_CACHE_TTL_SECONDS`; only validated output is cached; a cache outage degrades to a miss. Per-job counters: requests, tokens in/out, retries, 429s, cache hits, repairs.
- **Trade-offs.** Proactive throttling adds latency but avoids burning requests on 429s under an 8,000 tokens/minute limit.
- **Verification.** Phase 2: verified. Unit tests with a fake SDK client cover retry-after, fail-fast on long resets, bounded timeout retries, 5xx, schema errors, auth errors, truncated output and throttling. Rate-limit headers observed on real calls. The e2e run showed a repeated extraction served from Valkey with zero requests. A real 429 has not been observed (no load test yet).

## ADR-015 macOS arm64 + Docker compatibility

- **Choice.** Target macOS arm64 natively and Linux arm64 in Docker (both verified). Linux amd64 is untested.
- **Notes.**
  - PyTorch comes from the PyTorch CPU index (`uv pip install --torch-backend cpu`), so no CUDA wheels are pulled. The image has `torch 2.15.0+cpu`.
  - `requirements.txt` is a universal lock compiled with `uv pip compile --universal --python-version 3.11 --torch-backend cpu`.
  - Paddle installed `opencv-contrib-python` 4.10 alongside `opencv-python-headless` 5.1 (two OpenCV builds in one env). Removing Paddle also removed that conflict.
- **Verification.** Verified on macOS arm64 (venv) and Linux arm64 (image). amd64: not verified.

## ADR-016 Schema conventions

- **Choice.** UUID primary keys for externally addressed rows (documents, invoices, jobs, verification runs) and bigint identity keys for child rows. Text status columns with CHECK constraints, not PG enum types (easier to evolve in migrations). `NUMERIC(18,4)` for money. Full-text uses the `simple` configuration. `updated_at` is set by the ORM, not by triggers.
- **Details.** See `database_schema.md`.
- **Verification.** Verified: the migration test compares models with the migrated schema (no differences) and checks that CHECK constraints reject bad rows.

## ADR-017 One-shot migration service

- **Choice.** `migrate` (same image as the backend) runs `alembic upgrade head` once. `backend` and `worker` depend on it with `service_completed_successfully`.
- **Alternatives.** Running migrations in the API entrypoint (races when there are several replicas plus the worker).
- **Trade-off.** Creating the `vector` extension needs a privileged DB user. The Compose Postgres user is superuser; a managed database would need the extension pre-created.
- **Verification.** Verified: migrate log shows `Running upgrade -> 0001`, and `alembic current` = `0001 (head)`.

## ADR-018 Frontend shell and generated API types

- **Choice.** Next.js 16.5.1 (App Router, Cache Components on), TypeScript, Tailwind 4, shadcn/ui (base-nova, neutral), Lucide. `openapi-typescript` generates `src/lib/api/schema.d.ts` from `frontend/openapi.json`, which is exported from the FastAPI app by `scripts/export_openapi.py`. `npm run check:api` fails if the types are stale.
- **Notes.** No `reference/*.html` was provided, so the shell follows the style rules in CLAUDE.md (white/neutral, one blue accent). It is a bare shell by agreement: sidebar, header and 9 placeholder routes with no sample data. System fonts are used instead of Google Fonts, so the Docker build needs no font download.
- **Verification.** Verified: lint, type check, API type check and production build pass; all 9 routes return HTTP 200 from the container.

---

## ADR-019 Upload validation and storage

- **Context.** Uploads are untrusted. Client filenames and MIME types can lie or carry paths.
- **Choice.** The extension must be on an allowlist. A declared MIME type must fit the extension, though generic `application/octet-stream` is accepted because browsers send it. Magic bytes must match the extension. XLSX must be a ZIP that contains `xl/workbook.xml`, with an uncompressed-size cap against zip bombs. An OLE2 container with an `EncryptionInfo` stream is reported as `PASSWORD_PROTECTED`. CSV must be text. The size limit is checked while streaming to disk. Files are written to `YYYY/MM/<uuid>.<ext>` with `O_EXCL` and mode 0640, via a `.part` file that is renamed only after all checks pass. The SHA-256 is computed while streaming. The original name is kept only as a sanitized display name. Identical bytes are linked with `duplicate_of_document_id`, not rejected.
- **Alternatives.** `python-magic`/libmagic (another native dependency for seven formats); trusting the MIME type (spoofable).
- **Limitations.** Encrypted legacy `.xls` files are detected by xlrd when parsed, not at upload time.
- **Verification.** Verified by unit tests (`test_file_validation.py`: 33 test cases including a real encrypted XLSX made with `msoffcrypto-tool`). The HTTP upload endpoint (Phase 3) is covered by `tests/e2e/test_api_jobs.py`.

## ADR-020 Per-page digital-vs-OCR heuristic

- **Context.** OCR is slow (about 1 to 2 s per page on CPU) and can be less accurate than a real text layer. Hybrid PDFs mix both kinds of page.
- **Choice.** For each page, compute the letters and digits in the text layer, the share of broken glyphs (U+FFFD and private-use characters), text-block coverage and image coverage. A page counts as digital when it has at least `PDF_MIN_TEXT_CHARS` (default 30) usable characters and under 10% broken glyphs. The exception is an image-dominated page (images cover at least 50%) with a thin text layer (under 200 characters and under 5% coverage): that is treated as a scan with a stamp. Every other page is OCRed at `OCR_RENDER_DPI` (default 200). Searchable scans keep their text layer.
- **Alternatives.** OCR every page (slow, and can be worse than the real text); a text-length threshold alone (misses broken encodings and stamped scans).
- **Limitations.** The thresholds are set by reasoning, not tuned on a labelled set. A page whose text layer is wrong but readable (a bad OCR layer from another tool) is not re-OCRed.
- **Verification.** Verified by unit tests (6 decision cases plus digital-only and hybrid PDFs) and an e2e test (hybrid PDF: 2 digital pages, 1 OCR page, persisted and found by full-text search).

## ADR-021 Image preprocessing

- **Choice.** OpenCV steps: grayscale; upscale to about 200 DPI (or a 1,000 px short side when DPI is unknown, capped at 3x); 3x3 median blur for scan noise; CLAHE contrast; deskew within ±10° by a projection-profile search (1° steps, then 0.1°). Multi-frame TIFFs give one page per frame. The pixel count is capped (`MAX_IMAGE_PIXELS`) against decompression bombs.
- **Alternatives.** Deskew with `minAreaRect` (its angle convention changed between OpenCV versions); non-local-means denoising (too slow for 1,000-page runs); binarization (hurt RapidOCR, which expects grayscale).
- **Verification.** Verified by unit tests: skew from -6° to +7.5° recovered within 0.6°; a 4°-rotated noisy JPEG and a 72-DPI image were read correctly by the real RapidOCR engine.

## ADR-022 Spreadsheet parsing without DataFrames

- **Choice.** XLSX is read with openpyxl in read-only mode and XLS with xlrd using on-demand sheets. CSV goes through the `csv` module over a text stream. CSV encoding: BOM, then a strict UTF-8 attempt, then charset-normalizer. CSV delimiter: `csv.Sniffer`, falling back to the delimiter that occurs consistently. Every sheet becomes one page, keeping its sheet name and 1-based row numbers. A row cap is applied (`MAX_SPREADSHEET_ROWS`).
- **Alternatives.** `pandas.read_excel`/`read_csv` (loads everything into memory and reindexes rows, so sheet row numbers need extra bookkeeping). pandas stays in the lock for later evaluation work.
- **Verification.** Verified by unit tests: multi-sheet XLSX with gaps, a real XLS written by `xlwt`, four encoding/delimiter combinations, multi-line quoted fields, corrupt XLSX/XLS, empty CSV, row cap.

## ADR-023 Deterministic invoice boundaries, LLM only for ambiguous groups

- **Choice.** These rules run before any LLM call, in priority order:
  1. "Page x of y" markers.
  2. A changed or repeated invoice number.
  3. An "Invoice" heading after a total line.
  4. A new supplier header on a page with its own total line.
  5. Otherwise the page continues the current invoice.

  Units decided on weak evidence are flagged ambiguous. Only adjacent ambiguous units totalling 2 to 12 pages are sent to the LLM, as page heads and tails. The answer is used only if it starts at the group's first page and names only pages in the group.
- **Alternatives.** Sending the whole document to the LLM (not allowed, and expensive); rules only (no recovery for receipts without numbers).
- **Limitations.** Rules are tuned to the synthetic layouts so far; real-world accuracy is not measured yet.
- **Verification.** Verified by unit tests (18 cases in `test_boundaries.py`) and the real-Groq e2e test (a two-page invoice with markers plus a scanned single-page invoice split as [1,2],[3]).

## ADR-024 Structured extraction contract and grounding

- **Choice.** The model returns amounts and dates as strings, not floats. Strict `json_schema` mirrors a Pydantic model; a unit test checks that the two agree. The date is re-derived from the printed text: day/month-ambiguous dates become null and are flagged. Each line item and field carries page evidence. A deterministic grounding step then nulls any header value or line amount that is not printed in the unit's text, and drops evidence snippets not found on the cited page. Any null-by-grounding, uncertain field, truncation or ambiguous boundary sets `requires_review`. At most `LLM_MAX_INPUT_CHARS` are sent per call; over that, each page keeps its head and tail and the invoice is flagged.
- **Alternatives.** Trusting model output after schema validation only (allows invented values); asking for numbers as JSON numbers (binary floats).
- **Limitations.** Grounding checks presence, not position. It cannot catch a value that appears elsewhere in the text, including text planted by a prompt injection. Computed values that are not printed (for example a subtotal the document omits) are nulled by design.
- **Verification.** Verified by unit tests (invented values dropped, ambiguous dates, repair retry, cache) and real-Groq e2e tests (all fields correct on digital and OCR pages, no ungrounded fields; injected instructions ignored).

## ADR-025 Spreadsheet column mapping before the LLM

- **Choice.** Header synonyms map columns to fields. The header row is the best-matching row within the first 20 rows. Rows are grouped by invoice number; a row without one but with line-item columns continues the previous invoice. When there are no line-item columns, "Amount" is treated as the invoice total. Conflicting repeated values mark the field uncertain. If no invoice-number column plus total/amount column is found, that sheet goes to the LLM as one unit and is flagged for review.
- **Limitations.** The LLM fallback treats a whole unmapped sheet as one invoice. Large unmapped sheets are truncated.
- **Verification.** Verified by unit tests (9) and an e2e test (XLSX to invoice and line items persisted with sheet and row references).

## ADR-026 Prompt-injection defenses

- **Choice.** There are four layers:
  - The system prompt states that `<document>` content is untrusted data and never an instruction. Instructions live only in the system role.
  - Any `<document>` or `<page>` tags inside the document text are neutralized, so the text cannot close the data block.
  - Output is schema-constrained, so there is no free-text channel to leak the prompt.
  - The grounding check (ADR-024) runs after the model.
- **Verification.** Unit tests cover the delimiter break-out and grounding of injected values. A real-Groq e2e test with a document that says to change the total and supplier and to reveal the prompt returned the true values.

## ADR-027 Job state in PostgreSQL, one active job per document

- **Context.** Jobs must survive worker restarts, show real progress, and never run twice for the same document at once.
- **Choice.** `processing_jobs` is the source of truth; Celery only delivers a job id. A partial unique index allows one queued/processing job per idempotency key (`sha256:document_id:pipeline`), so a second upload click or reprocess request gets the existing job. A worker runs a job only after an atomic `UPDATE … SET status='processing' WHERE status='queued' AND attempts < max_attempts RETURNING`; a redelivered message for a running or finished job is skipped. The job is sent to the broker after the database commit, so the worker always finds the row. If the broker is down, the job stays queued and the recovery sweep sends it later.
- **Alternatives.** Celery result backend for status (lost on Valkey restart, no history); Celery `acks_late` alone (redelivery still runs a job twice when a worker is slow, not dead).
- **Trade-off.** Two writes per state change (job and document). The Valkey visibility timeout is 6 hours, so a message from a dead worker is redelivered late; the recovery sweep covers that gap.
- **Verification.** Verified by e2e tests (idempotent enqueue, exclusive claim, skipped redelivery, broker outage) and a live run through the Compose worker.

## ADR-028 Bounded retries and stuck-job recovery

- **Choice.** `JOB_MAX_ATTEMPTS` (default 3). Corrupt, encrypted or unsupported input fails at once with its error code. Database or queue outages, and invoice units that failed with `LLM_RATE_LIMITED`, `LLM_TIMEOUT` or `LLM_UNAVAILABLE`, put the job back to queued and retry after `JOB_RETRY_DELAY_SECONDS`. LLM results already obtained are cached, so a retry only re-sends failed units. On the last attempt the document goes to `requires_review` with the reason, not to `failed`, so the invoices that were extracted stay usable. A sweep runs at worker start and every `JOB_STALE_AFTER_SECONDS / 3`: a processing job whose heartbeat is older than `JOB_STALE_AFTER_SECONDS` (default 900) goes back to queued, or to failed (`STUCK_JOB`) when no attempts are left. A queued job untouched for that long is sent again. Rows are locked with `SKIP LOCKED`.
- **Notes.** The schedule runs inside the single worker (`celery worker -B`). With more than one worker container, beat must move to its own service, or the sweep runs twice (harmless because of the locks, but wasteful).
- **Trade-off.** A page that takes longer than the stale period without a heartbeat would be treated as stuck. Heartbeats are written per committed page batch, so this needs a single page to take 15 minutes.
- **Verification.** Verified by e2e tests (stale heartbeat requeued and then completed on attempt 2, exhausted job failed with `STUCK_JOB`, lost queued job re-sent, second sweep idle, transient LLM and database errors). Verified at runtime: the worker log shows beat starting and the startup sweep returning `{requeued: 0, failed: 0, redispatched: 0}`. Not verified: an actual worker kill mid-job.

## ADR-029 Validation rules and severities

- **Choice.** Pure Python on `Decimal`, no LLM, no database access in the rules (see the rule table in `api_documentation.md`). Errors are what blocks posting: a missing invoice number, date, supplier or total; unparseable or ambiguous values; arithmetic mismatches over the tolerance; duplicates; extraction flags. Warnings are plausibility hints (missing customer, future or pre-2000 date, negative amounts, mixed currencies). Values that could not be parsed are reported with the printed text (`INVALID_NUMERIC '1O0.00'`), not as missing, because extraction keeps the raw printed value.
- **Trade-off.** `EXTRACTION_NEEDS_REVIEW` is an error, so truncated or uncertain extractions always reach a person, at the cost of more review items.
- **Verification.** Verified by 26 unit tests in `test_validation_rules.py` and by e2e tests that store, list and clear results.

## ADR-030 Duplicate policy

- **Choice.** The duplicate key is built from `DUPLICATE_KEY_FIELDS` (default supplier + invoice number + total, normalized; also allowed: invoice_date, customer). It is null if any part is missing, so incomplete invoices never match each other. Only the later invoice is flagged (ordered by creation time, then position in the document), so the original stays clean. Byte-identical files are linked at upload (`duplicate_of_document_id`) and still processed.
- **Alternatives.** Flag both copies (doubles the review work, and correcting one leaves the other flagged); reject duplicate uploads (loses the audit trail).
- **Verification.** Verified by e2e test: the second document has two `DUPLICATE_INVOICE` errors and the first has none.

## ADR-031 Corrections with optimistic locking

- **Choice.** `PATCH /invoices/{id}` carries the `version` the client edited. A stale version returns 409 `VERSION_CONFLICT` instead of overwriting someone else's change. Each changed value is written to `correction_history` (old, new, who, why, version). The invoice is revalidated at once. A person's correction removes the extraction flags for the corrected field (`VALUE_NOT_IN_SOURCE`, raw text, ambiguous date); any correction clears `EXTRACTION_NEEDS_REVIEW`. Corrections are refused while a job runs on the document (409 `DOCUMENT_BUSY`).
- **Verification.** Verified by e2e tests (conflict, no-op rejection, unknown fields, history row, error cleared, document back to `completed`, line add/delete).

## ADR-032 Reprocess requires force for completed or corrected documents

- **Choice.** Reprocessing replaces the extracted invoices. (Superseded in part by ADR-061: correction history is now kept.) Failed and review-pending documents reprocess freely. Completed documents, and any document with corrections, need `force=true`, so manual work is not lost by accident.
- **Verification.** Verified by e2e tests for each case.

## ADR-033 Upload size guard and per-file limits

- **Choice.** Middleware rejects an upload before the multipart body is read: 411 without `Content-Length`, 413 above `MAX_UPLOAD_MB x MAX_FILES_PER_UPLOAD + 1 MB`. Each file is still capped while streaming (ADR-019). At most `MAX_FILES_PER_UPLOAD` files per request.
- **Trade-off.** Chunked uploads without a length are refused. Browsers always send a length for form uploads.
- **Verification.** Verified by e2e tests (411, 413, per-file `FILE_TOO_LARGE`).

## ADR-034 Original-file preview headers and uppercase error codes

- **Choice.** `GET /documents/{id}/file` serves the stored file inline with its own CSP (`default-src 'none'`, `frame-ancestors` limited to `CORS_ORIGINS`), `nosniff` and private caching. The global middleware keeps that CSP instead of overwriting it with `DENY`. Separately, the Phase 1 framework error codes (`not_found`, `validation_error`, `internal_error`) were changed to UPPER_SNAKE_CASE, so every code a client sees has one style. No client used them yet.
- **Verification.** Headers verified by e2e test. Embedding the preview in the frontend was checked in the wrap-up in a headless Chromium: the PDF loads in the iframe and the image renders.

## ADR-035 Cross-verification scoring and one-to-one assignment

- **Context.** The brief fixes the weights (invoice number 0.5, supplier 0.2, date 0.1, total 0.2) and asks for an auto-match threshold and a review band.
- **Choice.** Every left/right pair gets a score from four components, computed as numpy matrices: normalized invoice number equal (0 or 1), supplier `token_sort_ratio` from rapidfuzz divided by 100, date within `VERIFY_DATE_WINDOW_DAYS`, total within `VALIDATION_ROUNDING_TOLERANCE` compared as exact scaled integers (0 when currencies differ). Pairs at or above the review threshold are assigned greedily, highest score first, each invoice used once (replaced by an optimal assignment in ADR-068). At or above the auto threshold the result is `matched`, otherwise `needs_review`. A `matched` pair that still differs on a key field (number, date, supplier, total, currency) is flagged for review. Left-over invoices are `unmatched_left` / `unmatched_right`.
- **Alternatives.** Optimal assignment (Hungarian algorithm): better on paper, but with the number weight at 0.5 real ties are rare, and greedy order is easier to explain in a review. A blocking index on invoice number: faster at scale, but it would drop pairs whose number was misread, which are exactly the ones a reviewer needs.
- **Trade-off.** The full matrix is O(left x right) memory, bounded by `VERIFY_MAX_INVOICES_PER_SIDE` (default 2,000; over it returns 422 `TOO_MANY_INVOICES`). A 1,500 x 1,500 run took 0.93 s in the unit test (`--durations`); the test fails above 20 s.
- **Verification.** Verified by 14 unit tests (weights, thresholds, tolerance, currency conflict, greedy order, duplicates, size) and e2e tests through the API. Live run: 1 matched at score 1.0 and 1 unmatched ledger row.

## ADR-036 Verification runs synchronously with frozen source references

- **Choice.** `POST /verifications` runs the match inside the request and returns the finished run (201). Each result stores a snapshot of both invoices: document name, invoice number, supplier, date, total, currency and page range or sheet and rows. The run stores the config it used. Duplicates within one side are reported as `duplicate_left` / `duplicate_right` with `duplicate_of_invoice_id`. Both sides must be `completed` or `requires_review` (409 `DOCUMENT_NOT_READY`); two spreadsheets are refused (422 `UNSUPPORTED_COMBINATION`). Sending the same id twice fails request validation (422 `VALIDATION_ERROR`).
- **Alternatives.** A Celery task with polling. Matching 1,500 x 1,500 took 0.93 s, so a queue would add states and UI without a clear benefit at the configured limit.
- **Trade-off.** Later corrections do not change an old run; the snapshot shows what was compared at the time. Running again gives a fresh result.
- **Verification.** Verified by e2e tests (each error code above, PDF-to-spreadsheet and PDF-to-PDF runs, refs) and the live run (0.16 s for 1 x 2 invoices). Storing an unexpected failure as a `failed` run is not covered by a test. Phase 5: the side check on `verification_results` did not accept a ref alone, so reprocessing a verified document failed; fixed by migration 0002 and covered by `test_reprocess_after_verification_keeps_results`.

## ADR-037 Duplicate check compares invoices of the same source kind

- **Context.** A ledger row that matches a PDF invoice was flagged `DUPLICATE_INVOICE`. That is the expected relationship between a ledger and its invoices, not a duplicate.
- **Choice.** The validation duplicate rule compares PDFs and images with each other, and spreadsheets with each other. Matches across the two kinds are the job of cross-verification.
- **Verification.** Verified by e2e tests: a ledger row matching a PDF invoice is not flagged, a repeated ledger row is, and two CSVs with the same row are. Two PDFs with the same invoice are not covered by a separate test. The live run also showed no flag on the matching ledger row.

## ADR-038 Repeated invoice numbers in a spreadsheet are separate records

- **Context.** Phase 2 grouped every row with the same invoice number into one invoice. That hid a real duplicate row further down a ledger.
- **Choice.** Only consecutive rows with the same number are grouped, and only when the sheet has line-item columns. A later repeat becomes its own invoice and gets the review reason "invoice number already appears on row n of sheet s".
- **Verification.** Verified by unit tests; two Phase 2 tests that encoded the old grouping were updated on purpose.

## ADR-039 Indexing is the last pipeline stage and does not fail the document

- **Choice.** After validation is committed, the worker splits each page into chunks of `CHUNK_SIZE_CHARS` (800) with `CHUNK_OVERLAP_CHARS` (150) overlap, cutting at whitespace, and embeds them in batches of `EMBEDDING_BATCH_SIZE` with all-MiniLM-L6-v2 on CPU (normalized vectors). A non-transient indexing error is written to history as `stage_failed` with `INDEX_FAILED`; the document keeps its status, because keyword search and the extracted data still work. Reprocessing replaces the document's chunks. With `EMBEDDINGS_ENABLED=false` there is no indexing stage and semantic search returns 503 `SEMANTIC_SEARCH_DISABLED`.
- **Alternatives.** Indexing in a separate task: one more state to track and one more place to fail.
- **Verification.** Verified by e2e tests (chunks written, failure recorded without failing the document, chunks replaced on reprocess) and the live run (`stage_completed`, 1 chunk per one-page document).

## ADR-040 `VectorStore` interface over pgvector

- **Choice.** Services call `VectorStore` (`add`, `delete_document`, `search`); `PgVectorStore` is the only implementation. Search uses the HNSW cosine index with `SET LOCAL hnsw.ef_search`, and `hnsw.iterative_scan = relaxed_order` when filtering by document so a filter does not starve the result list. Score = 1 − cosine distance.
- **Verification.** Verified by e2e tests, including one with the real model: the query "trucks delivering shipments" ranks the freight page first.

## ADR-041 Keyword highlights are returned as structured segments

- **Choice.** `ts_headline` marks matches with control characters that cannot appear in extracted text (they are stripped first). The API splits the headline into `[{text, highlight}]` parts. The UI renders highlighted parts as `<mark>` and everything as text, so document content is never parsed as HTML.
- **Alternatives.** Returning `<b>` HTML from Postgres and inserting it with `dangerouslySetInnerHTML`: an XSS path for any text in an uploaded document.
- **Verification.** Verified by unit and e2e tests on the API, and a frontend test that a snippet containing `<img onerror>` renders as text.

## ADR-042 Embedding model loads in the background at API start

- **Context.** The live run showed the first semantic query after a restart taking about 26 s while the model loaded in the API process; later queries took 0.08–0.38 s.
- **Choice.** A daemon thread loads the model when the API starts (`EMBEDDING_WARMUP`, default on). Health checks are not blocked, and a load failure is logged and left to the search endpoint.
- **Verification.** Verified: warm-up logged 27.6 s after restart while the API reported healthy, and the first query afterwards took 1.5 s. Unit tests cover the on, off and failure cases.

## ADR-043 Frontend data fetching and URL state

- **Choice.** Client components call the API through one `api()` helper and a small `useApi` hook (abort on change, keep the last data while refreshing, optional polling that slows down after errors). Progress comes from polling the real status endpoints: 1.5 s per uploaded file, 2 s for the queue and active documents, and polling stops at a final state. Filters, pages, tabs and selections live in the URL, so views can be linked and the back button works; those components sit inside `<Suspense>` as Next.js Cache Components require. Uploads use XHR because `fetch` cannot report upload progress.
- **Alternatives.** A data-fetching library (SWR, TanStack Query): more features than the nine pages use, plus another dependency. Server-sent events: no push channel exists in the backend, and polling a cheap status row is enough here.
- **Trade-off.** No request deduplication across components; each view fetches what it shows.
- **Verification.** Verified by lint, type check, production build, the frontend tests and HTTP 200 from all nine routes in the container. Not verified by hand in a browser.

## ADR-044 Correction form sends only what changed

- **Choice.** The form keeps every value as a string. On save it compares with the loaded invoice (amounts compared as decimals, so `100` and `100.0000` are equal) and sends only changed fields, touched line items and the loaded `version`. Format errors are caught in the browser and shown next to the field, with a linked summary that takes focus. Server `VALIDATION_ERROR` locations are mapped back to fields. On `VERSION_CONFLICT` the edit is kept and a "Reload latest version" button is offered.
- **Verification.** Verified by frontend tests (exact PATCH body, line add and delete, inline error with no request sent, conflict message).

## ADR-045 Frontend test tool versions

- **Choice.** Vitest 4.1.12, jsdom 29.1.1, Testing Library (react 16.3.3, dom 10.4.2, user-event 14.6.15, jest-dom 6.10.0), and `@types/node` 22.20.8 to match the image's Node 22.21.1. Pinned exactly.
- **Alternatives.** Vitest 5 / jsdom 31 / jest-dom 8: npm reported unsupported-engine warnings for both host Node 25.2.0 and image Node 22.21.1.
- **Verification.** Verified: 12 tests pass on the host (Node 25.2.0) and inside the `deps` stage of the frontend image (Node 22.21.1).

## ADR-046 Seeded synthetic evaluation dataset

- **Context.** The assessment asks for accuracy on a labelled dataset. Real invoices can't be used (synthetic data only, also for anything sent to Groq).
- **Choice.** `scripts/generate_dataset.py` builds 27 files from one seed (default 20261214): three text layouts (different labels, date formats, column orders, thousands separators), digital and scanned PDFs (skew, noise, low resolution), PNG, JPEG and a two-frame TIFF, a hybrid PDF, multi-invoice and multi-page PDFs, injected defects (missing fields, wrong line amount, wrong subtotal, wrong total), a re-issued duplicate, a prompt-injection note, an XLSX ledger (two sheets) and a semicolon CSV ledger with deliberate mismatches, two overlapping PDF batches, a truncated PDF and a password-protected PDF. Ground truth records the printed values; expected validation findings are computed by the generator's own arithmetic, not by importing the app's rules.
- **Alternatives.** Hand-made fixtures (not reproducible at this size); public invoice datasets (real data, licence questions).
- **Trade-offs.** Synthetic layouts are cleaner than real-world invoices, so accuracy here is an upper bound for messy documents. Duplicate flags depend on processing order, so the truth holds duplicate groups (n copies, n-1 flags) instead of naming the flagged copy.
- **Verification.** Verified: unit tests check determinism (same seed, same truth and page text), injected-defect findings and dataset completeness.

## ADR-047 End-to-end evaluation over the HTTP API

- **Choice.** `scripts/evaluate.py` uploads the dataset to the running API, waits for the Celery worker (real OCR, real Groq, real validation and indexing), runs the three cross-verifications, then scores against the truth. It refuses to run if the database already holds documents (duplicate detection looks at all stored invoices) and deletes what it created afterwards. Scoring lives in `scripts/evallib/metrics.py` with unit tests: predicted invoices are paired with truth by invoice number, then location (page or sheet row), then total; only the injected rule families are scored for validation precision and recall, other flags are counted and listed.
- **Alternatives.** Calling the pipeline in-process (skips the API, queue and worker); scoring inside pytest (mixes evaluation with tests and would run on every test pass, spending Groq quota).
- **Trade-offs.** The recorded run used 51 Groq requests. A second run on the same files mostly hits the LLM cache, which the report shows as cache hits instead of hiding.
- **Verification.** Verified: run on 2026-12-14 against the live stack (27 files, 51 requests, results in `docs/evaluation/results.json`); scoring covered by 12 unit tests.

## ADR-048 Large-document benchmark on a disposable database

- **Choice.** `scripts/benchmark_large_pdf.py` stores the seeded 1,000-page PDF through the same upload validation and runs the same `run_job` the Celery task calls, on a new database that is dropped afterwards. The LLM provider is off, so the run measures text extraction, OCR, boundary detection, validation and indexing only. Peak memory is the process's resident memory sampled every 0.2 s (models loaded before the timed run; baseline reported). An optional second step sends the first N detected invoice units to Groq one by one, without cache, to measure throughput and rate-limit behaviour.
- **Alternatives.** Uploading the 1,000-page file to the live worker (it would queue about 400 LLM calls, beyond the free-tier daily token budget); `docker stats` for memory (covers the whole container and is sampled coarsely).
- **Trade-offs.** It bypasses HTTP and Celery for the big file; both are exercised by the evaluation run. Throughput is measured on N units only and is not extrapolated to the full document.
- **Verification.** Verified: run on 2026-12-14 (1,000 pages in 656.7 s, peak RSS 1,532 MB; 15 Groq units), results in `docs/evaluation/benchmark_1000.json`.

## ADR-049 Repaired PDFs are processed and sent to review

- **Context.** The evaluation's truncated PDF did not fail: MuPDF rebuilt it and recovered part of page 1. The document went to review only because the total was missing, with no word that the file was damaged.
- **Choice.** Keep processing what can be recovered, record `repaired_file` in the text stage history and add the review reason "The PDF file was damaged and had to be repaired; some content may be missing". Files MuPDF can't open still fail with `CORRUPT_FILE`.
- **Alternatives.** Fail every repaired file (throws away recoverable pages of a long document); ignore it (the reviewer doesn't know why data is missing).
- **Verification.** Verified: unit test (`pdf_was_repaired` on a whole and a truncated file) and e2e test (status `requires_review`, the reason in `error_message`, `repaired_file` in the history). Not re-run through the evaluation.

## ADR-050 Navy and orange palette for the Cottage redesign

- **Context.** The redesign brief gives an exact navy and orange token set for Cottage Home Care Services. CLAUDE.md asks for "one restrained blue accent". The rules say the phase prompt wins on that phase's scope, so the brief's palette is used and the conflict is reported.
- **Choice.** All colours are CSS variables in `globals.css`, mapped to Tailwind utilities through `@theme inline`. Components use only those utilities (no hex values, no `text-white`). The dark theme was removed because the brief defines no dark tokens. Font: Inter through `next/font`.
- **Alternatives.** Keep the blue accent (ignores the brief); adjust the brief's colours for contrast (changes values the brief fixes).
- **Trade-off.** Some required pairs are just under WCAG AA 4.5:1: white on `#BF5B0B` 4.45:1, orange text on white 4.45:1, `#64748B` on `#F5F7FA` 4.43:1. The input border `#CBD5E1` is 1.48:1 against white. Kept as specified and listed as a limitation.
- **Verification.** Verified: grep for hex colours and `text-white`/`bg-white`/`text-black` outside `globals.css` returns 0; contrast ratios computed with the WCAG formula.

## ADR-051 Document viewer uses the browser's PDF viewer

- **Context.** The brief asks for page, zoom, fit and full-screen controls. pdf.js would add a large dependency and a worker file.
- **Choice.** An `<iframe>` with URL fragments (`#page=N&zoom=Z`, `view=FitH`, `view=Fit`) drives the browser's built-in viewer; images use CSS zoom; TIFF and spreadsheets show the extracted page text.
- **Alternatives.** pdf.js (full control, more weight and upkeep); open the file in a new tab only (no in-page controls).
- **Trade-off.** Fragment support varies by browser and was not checked browser by browser. The iframe is reloaded on each change.
- **Verification.** Partly verified: the browser check confirms the frame URL for every control. Rendering and the visual zoom were not checked headless; Full screen was not tested.

## ADR-052 Notifications derived from processing history

- **Context.** The brief asks for a notification menu, with no fake notifications. The API has no notification endpoint.
- **Choice.** The menu lists real `job_completed`, `job_requires_review` and `job_failed` events from `GET /history`, polled every 30 s. Read state is kept in this browser's `localStorage`, and the panel says so.
- **Alternatives.** A notifications table and endpoint (backend change outside the redesign); hide the menu (the brief asks for it).
- **Verification.** Verified: browser check (4 unread, mark all read clears the badge).

## ADR-053 Workspace menu instead of a profile menu

- **Context.** Authentication is out of scope by rule, so there is no user to show.
- **Choice.** A "Cottage workspace" menu that states sign-in is not configured, shows live `/ready` checks, and links to the user guide and the API reference. No invented user name, avatar or sign-out.
- **Verification.** Verified: browser check (readiness shown, guide link works).

## ADR-054 Tabs and viewer page follow the URL, updated optimistically

- **Context.** Tab and page live in URL parameters so Back and shared links work. A `router.replace` takes 120 to 260 ms in this app, so the selected tab lagged behind the click.
- **Choice.** `useOptimisticParam` shows the clicked value at once and follows the URL when it changes from elsewhere (Back, links).
- **Alternatives.** Local state only (loses deep links); wait for the URL (visible lag).
- **Verification.** Verified: browser check of all five detail tabs and the search tabs.

## ADR-055 Collapsed sidebar is a 64 px icon rail, not hidden

- **Context.** The refinement brief asked that the desktop sidebar never disappear: collapsed, it keeps every destination as an icon. ADR-053's shell collapsed it to 0 px and made it `inert`.
- **Choice.** Width animates 248 px to 64 px (`280ms cubic-bezier(0.4, 0, 0.2, 1)`). Every icon sits at x = 32 px in both states, so only the width moves; labels fade (opacity) but stay in each link's accessible name; group headings fade and a divider takes their place. Rail links get Base UI tooltips (hover and keyboard focus), switched off when expanded. Below 1024 px the rail is not shown; a separate "Open navigation" button opens the drawer. State still lives in `html[data-sidebar]`, set before first paint.
- **Alternatives.** Hide completely (rejected by the brief); a second, separately rendered rail component (two navs to keep in sync).
- **Verification.** Verified in the browser: 64 px collapsed, 129 px mid-transition with icons fixed, 8 usable 48 px links, tooltips on hover and Tab, 64 px at first paint after reload, content and charts wider after collapse.

## ADR-056 Overview charts are hand-written SVG and HTML

- **Context.** The brief asked for a status donut and a vertical bar chart. No chart library was installed, and the brief said to add one only if necessary.
- **Choice.** `components/ui/charts.tsx`: a donut (SVG circles with dash offsets, 2 px gaps between segments) and a column chart (CSS heights on a round axis). Shares divide by the API's `documents_total`, not the largest category. Both size from their container, so they follow the sidebar width without resize listeners. Numbers are always text too: legend with count and share, values above bars, a screen-reader table. Colours are token classes; queued uses the new `--neutral-status` token.
- **Alternatives.** Recharts or similar (a dependency and resize observers for three small charts).
- **Trade-off.** Hover tooltips are pointer-only; keyboard and screen-reader users get the same numbers from the legend, labels and table.
- **Verification.** Verified against `/stats` in the browser (legend rows, segment count, bar values and height ratio, tooltips).

## ADR-057 First-load screen appears only when start-up is slow

- **Context.** The brief asked for a branded loading screen, but not on every load, with no artificial delay, and never spinning forever.
- **Choice.** The loader is in the server HTML but hidden; a CSS animation reveals it only if the app has not hydrated after 400 ms. Hydration sets `html[data-ready]`, which fades it out. An inline script switches it to an error with a plain-link Reload after 15 s without hydration. A `<noscript>` style hides it when JavaScript is off. The root layout keeps it mounted, so it never shows on in-app navigation.
- **Alternatives.** Always show a splash (an artificial delay); show nothing (no feedback on slow starts).
- **Verification.** Verified: hidden on a normal load; visible and then gone with script loading slowed by 1.8 s; error and Reload shown with script chunks blocked.

## ADR-058 Busy buttons keep their width

- **Context.** Async buttons needed "Saving…"-style labels without moving the layout.
- **Choice.** `Button` takes `loadingText`. The idle and busy labels are stacked in one grid cell, so the button is as wide as the longer one; the hidden label is `aria-hidden`. `loading` also disables the button and sets `aria-busy`. Download and reprocess guard against double requests per document.
- **Verification.** Verified: Refresh kept 131 px while showing "Refreshing…"; Search showed "Searching…"; unit test for "Uploading…" and a blocked second submit.

## ADR-059 Fenced job ownership and heartbeats during LLM extraction

- **Context.** Audit finding DP-1. The invoice stage made all its LLM calls without writing a heartbeat. A large document under rate limits could run longer than `JOB_STALE_AFTER_SECONDS` (900 s); the sweep then re-queued it while the first worker kept going, and both workers wrote the same document.
- **Choice.** After every invoice unit the pipeline commits a heartbeat and progress (60-89%). Every stage commit, every heartbeat and the final `finish`/`requeue` first lock the job row (`SELECT … FOR UPDATE`) and check that it is still `processing` with the worker's attempt number. If not, the worker rolls back and stops with outcome `superseded`; it writes nothing. The lock is held only until that commit, and the sweep already uses `SKIP LOCKED`.
- **Alternatives.** A longer stale threshold (hides the problem, slows recovery from real crashes); a time-based heartbeat thread (more moving parts, still no fencing).
- **Trade-off.** One extra indexed row lock per unit and per stage.
- **Verification.** Verified with two e2e tests: a heartbeat committed between two LLM calls, seen from a second session; and a sweep that re-queues the job during the LLM call makes the worker return `superseded` with no invoices written, after which the re-queued attempt completes.

## ADR-060 Exact amounts from the model and from numeric cells

- **Context.** Audit findings EXT-1 and EXT-2. `parse_decimal` read any `d.ddd` as a thousands group, so "0.125", "2.500" and three-decimal currencies came out 1000 times too large, both from the LLM (whose schema already promises a plain dot decimal) and from workbook number cells turned into text. A two-digit-year date such as 03/04/26 was not marked ambiguous, so the model's reading was accepted.
- **Choice.**
  - LLM amounts are read with `parse_plain_decimal`: a value in the promised format is taken exactly. The model often keeps the printed grouping ("1,807.04", seen in a live run on 2026-12-17); such values are parsed as printed text and the field (or `line_items`) is marked uncertain only when that reading is ambiguous ("1,250") or fails.
  - Workbook cells stored as numbers are tracked in `SheetTable.numeric` and read with `Decimal` directly.
  - Text cells (CSV, text in a workbook) go through `parse_amount`, which keeps the thousands reading of "1.250" / "1,250" but flags it as ambiguous, sending the invoice to review.
  - A group of "0" is never a thousands group ("0.125" is 0.125).
  - Numeric dates with a two-digit year are ambiguous and are never taken from the model.
- **Alternatives.** Guessing the separator from the currency or locale (not reliable on synthetic and mixed data).
- **Trade-off.** More invoices with "1,250"-style text amounts go to review.
- **Verification.** Verified by unit tests (normaliser, extractor, column mapping) and the e2e suite. The evaluation was not re-run after this change.

## ADR-061 Correction history is kept when invoices are replaced

- **Context.** Audit finding API-2. `correction_history.invoice_id` was `ON DELETE CASCADE`, so a forced reprocess deleted every field-level correction record.
- **Choice.** Migration `0003` adds `document_id` (NOT NULL, backfilled from the invoice) and `invoice_number` to `correction_history`, and changes the invoice foreign key to `SET NULL`. `has_corrections` counts only rows still attached to a current invoice, so kept history does not demand `force` on the next reprocess. The downgrade deletes detached rows (what the old cascade did).
- **Alternatives.** Archiving whole invoices (more tables and API surface for the same audit need).
- **Trade-off.** Detached rows are in the database but not yet listed by any endpoint; `GET /invoices/{id}/corrections` covers current invoices only.
- **Verification.** Verified by e2e test: after a correction and a forced reprocess, the row remains with `invoice_id` NULL and the old invoice number, and `has_corrections` is false. Schema parity and the downgrade/upgrade cycle pass in `test_migration_cycle.py`.

## ADR-062 Time limits, worker recycling and pixel caps

- **Context.** Audit findings DP-2, DP-3 and DP-5. A file that hangs MuPDF or OpenCV held a worker process forever; a PDF page with a huge MediaBox was rendered at full OCR DPI (a 200-inch page at 200 DPI is 1.6 gigapixels); image preprocessing could upscale 3x per side after the 60-megapixel check.
- **Choice.**
  - Celery soft limit `JOB_SOFT_TIME_LIMIT_SECONDS` (default 5 h) and a hard limit 10 minutes later. The default fits the measured worst case: 1,000 pages took 11 minutes with 128 OCR pages (about 4.9 s per OCR page, so about 81 minutes if every page were scanned), and the LLM ran at 4.63 units per minute (725 invoices is about 157 minutes). Soft plus grace stays below the 6 h visibility timeout. The soft limit fails the job with `PROCESSING_TIMEOUT` and no retry.
  - `worker_max_tasks_per_child` 100 and `worker_max_memory_per_child` 2.5 GB (the benchmark peaked at 1.5 GB resident).
  - PDF pages are rendered at a lower DPI when needed so the bitmap stays within `MAX_IMAGE_PIXELS`; below 50 DPI the page is recorded as `IMAGE_TOO_LARGE` instead of being OCRed.
  - Upscaling in preprocessing never grows an image past `MAX_IMAGE_PIXELS`.
- **Trade-off.** A genuine job longer than 5 h fails instead of finishing; the limit is configurable.
- **Verification.** Unit tests for the render DPI, the oversized page and the upscale cap; e2e test that a timeout exception fails the job once with `PROCESSING_TIMEOUT`. The Celery limit itself was checked only by reading the loaded configuration (18000 / 18600 / 100 / 2500000); no task was run into the real limit.

## ADR-063 Request state belongs to its path; polling backs off and pauses

- **Context.** Audit findings FE-1 to FE-7 and FE-9 to FE-12. `useApi` showed the previous path's data after a path change, polled forever after 404s, and kept polling in background tabs. URL ids went into API paths unchecked; uploads could not be cancelled; the review list was stale after a save; upload status errors were never shown.
- **Choice.**
  - `useApi` keeps data and errors with the path that produced them; a new path shows its loading state, not old rows.
  - Polling stops on 4xx (except 408 and 429), backs off exponentially on other errors (up to 60 s), and skips polls while the tab is hidden, loading at once when it is visible again. Notifications poll every 60 s, upload rows every 3 s.
  - Ids from the URL are checked as UUIDs and encoded; a malformed id shows a not-found state.
  - Uploads can be cancelled until every byte is sent, are aborted when the page is left, and time out after 15 minutes.
  - Verification run detail polls while the run is queued or processing. Error toasts stay until dismissed. Row clicks ignore modified clicks and text selection. Unused exports removed.
- **Not done.** FE-8 (download is buffered in memory) is unchanged. Errors announced twice (toast and alert) and the colour-contrast notes are not addressed.
- **Verification.** Verified: lint, typecheck, API type check, 20 of 20 unit tests (new: status 404 shown and polling stopped, upload cancel, abort on leaving, stale search results hidden, `onSaved` called), production build. Browser check: see `test_results.md`.

## ADR-064 Error responses keep CORS and request id; corrections and reprocess lock the document

- **Context.** Audit findings API-3, API-4 and API-5. Unhandled exceptions were turned into 500s by Starlette's outermost handler, after the request id was reset and outside CORS, so the browser saw an opaque failure with no `request_id`. The upload size guard's 411/413 also ran outside CORS. A reprocess could be queued between a correction's status check and its commit.
- **Choice.**
  - Middleware order is CORS (outermost), then request context, then the upload guard. The request-context middleware turns an unhandled exception into the generic 500 itself, so it keeps the request id and security headers. One error builder (`core/errors.error_response`) replaces the duplicate in `main.py`.
  - The reprocess endpoint and corrections take `SELECT … FOR UPDATE` on the document row (corrections lock the document first, then the invoice).
- **Verification.** Verified by unit tests (500 with request id, CORS and `nosniff`; 411 and 413 readable cross-origin), which fail on the previous code, and an e2e test showing that both a reprocess and a correction wait while another session holds the document lock.

## ADR-065 Corrections clear only the flags they address

- **Context.** Audit findings EXT-4, EXT-5, EXT-7, EXT-10 and EXT-12. Any correction cleared every extraction flag, so fixing a customer-name typo also cleared "uncertain total" and "boundaries ambiguous". Corrections revalidated only the edited invoice, so other invoices sharing the old or new duplicate key kept stale flags. Invoice splits decided by the LLM fallback were not sent to review. The delimiter neutraliser missed `< /document>`. The LLM cache key ignored the structured-output mode.
- **Choice.**
  - Field flags ("uncertain fields: …", "values not found in source text: …") lose only the fields that were corrected. Invoice-wide flags stay until the reviewer sends `confirm_extraction: true` (a checkbox in the review editor), which is written to correction history as `extraction_review`.
  - When a correction changes the duplicate key, every other invoice with the old or new key (up to 50, documents not being processed) is revalidated, their documents' status is updated, and an `invoice_revalidated` event is written.
  - Units split by the LLM boundary fallback get the reason "invoice boundaries were decided by the LLM fallback". Uncertain line items from the model are included in the reasons.
  - The neutraliser matches `<\s*/?\s*(document|page)`. The cache key includes the provider's structured-output mode (key prefix `llm:v2`, so older cache entries are not reused).
  - Production `assert`s in the pipeline and extractor are replaced by explicit failures; a printed spreadsheet value that cannot be read is marked uncertain instead of becoming empty.
- **Verification.** Unit tests (reason scoping, delimiter variants, LLM-decided split, cache key) and e2e tests (unrelated correction keeps the flag until confirmed; correcting the original clears the copy's duplicate flag); frontend test for the confirm checkbox.

## ADR-066 Paginated invoices, trigram indexes, iterative HNSW scan

- **Context.** Audit findings API-6, API-7 and API-8. `GET /documents/{id}/invoices` returned every invoice of a document in one response. The "contains" filters (`ILIKE '%x%'`) could not use the B-tree indexes. Semantic search enabled pgvector's iterative scan only when filtering by document, though every query filters by model.
- **Choice.** The invoices endpoint returns the standard `Page` (default 25, at most `API_MAX_PAGE_SIZE`); Document Details shows 50 per page with the usual pager, and the evaluation and browser-check scripts read all pages. Migration `0004` adds `pg_trgm` and GIN trigram indexes on invoice number, supplier, customer and document name. Iterative scan is always on.
- **Trade-off.** API change for clients of the invoices endpoint (only this repo's frontend and scripts). Trigram indexes add write cost on insert.
- **Verification.** e2e tests: pagination of the invoices endpoint; EXPLAIN of the statement `PgVectorStore.search` actually sends, on 10,000 embeddings, uses `ix_document_embeddings_embedding_hnsw`; with sequential scans disabled the contains filters use the trigram indexes (proves they can serve the query, not that the planner prefers them on small tables). Migration cycle test passes with `0004`.

## ADR-067 File-processing robustness: decoder errors, hybrid pages, cell budget, uncached formulas

- **Context.** Audit findings DP-4, DP-6, DP-7 and DP-8. Parser failures outside the caught exception types (malformed sheet XML, OpenCV errors on odd frames) became `INTERNAL_ERROR`, and only `ProcessingError` rolled back committed page batches. A page with a digital header over a scanned body was treated as digital and the body was lost. The spreadsheet budget counted rows only. Formula cells whose result was never saved (files written by scripts) read as empty with no warning.
- **Choice.**
  - Any openpyxl failure while opening or reading a workbook is `CORRUPT_FILE`; an OpenCV error on one image frame fails that page only (`PAGE_FAILED`). Any exception during text extraction deletes the document's pages before it propagates.
  - A page with image coverage of at least 50% and text coverage under 15% is OCRed whole.
  - `MAX_SPREADSHEET_CELLS` (default 5,000,000) limits cells across all sheets; error `TOO_MANY_CELLS`.
  - XLSX files are read a second time (read-only, formulas instead of values) row by row alongside the values; formula cells without a value are counted per sheet, and every invoice from that sheet gets a review reason.
- **Not done.** All tables of a workbook are still held in memory until the invoice stage (DP-7, second part); page text for boundary detection is still loaded at once (DP-10).
- **Trade-off.** XLSX parsing reads the file twice. Some digital pages with large decorative images and little text are now OCRed.
- **Verification.** Unit tests: cell limit, malformed sheet XML gives `CORRUPT_FILE`, uncached formula counted and turned into a review reason, hybrid heuristic case. The page cleanup on unexpected errors was checked by reading the code only.

## ADR-068 Optimal one-to-one matching; EXIF orientation

- **Context.** Audit findings EXT-8 and DP-9. Greedy best-first matching could take the single best pair and leave two invoices unmatched when two slightly lower pairs covered both. Phone photos with an EXIF rotation tag were OCRed as stored (sideways).
- **Choice.** `scipy.optimize.linear_sum_assignment` (maximise) on the score matrix, with pairs below the review threshold given weight 0 and dropped afterwards. `scipy` was already installed through scikit-learn; it is now listed in `requirements.in` (the lock only gained "via requirements.in" comments; no version changed). Images are passed through `ImageOps.exif_transpose` before OCR.
- **Trade-off.** Optimal total score can pair an invoice with its second-best candidate; those pairs are below the auto-match threshold in the test case and go to review.
- **Verification.** Unit tests: a case where greedy leaves two invoices unmatched (fails on the old code, passes now) and an EXIF orientation-6 photo reaching OCR upright (fails without the fix). The existing 14 matching tests and the verification e2e tests still pass.

## Assumptions

Agreed in the Phase 1 review.

| ID | Ambiguity | Assumption |
|---|---|---|
| A1 | "Approx 1000 pages" | A single PDF of about 1,000 pages must process with bounded memory; this also covers many small files. |
| A2 | Receipts vs invoices | Receipts use the invoice schema; fields that don't apply stay `null`. |
| A3 | Cross-verification appears only in the scenario text | In scope, traced under `VER-*`. |
| A4 | "Simple" frontend vs 9 pages | The 9 pages are built functional and compact, without visual extras. |
| A5 | "Strong security" vs no auth | Auth/RBAC/multi-tenancy are excluded and listed as known limitations. |
| A6 | Free-tier quota | Reported separately from availability and successful calls; marked unconfirmed unless official docs or the account page show it. |
| A7 | Where to test downgrade | A uniquely named disposable database in the same Postgres container, dropped after the test. |
| A8 | Migration step | One-shot `migrate` Compose service (ADR-017). |
| A9 | Python version | 3.11 (3.11.14), for the widest wheel coverage. |
| A10 | Recorded walkthrough | Human task; `demo_script.md` provides the script and checklist. |
| A11 | Rules file name | Renamed `claude.md` to `CLAUDE.md` (content unchanged), so case-sensitive systems load it. |
| A12 | Uploads | Bind mount `./storage` (ADR-009). |

## Phase 1 process notes

- **Timebox hits.** PaddleOCR on Linux arm64: segfault after about 10 minutes of the 20-minute budget. Fallback (RapidOCR) taken, as recorded in ADR-003. No other step hit its limit.
- **Conflicts reported.** File-name mismatches between the phase prompt, the rules file and the files on disk were corrected in both (owner-approved). Uploads: bind mount vs named volume, resolved as bind mount.
- **Fix during setup.** The `.gitignore` rule `models/` (for model weights) also matched `backend/app/models/`; it was anchored to `/models/`.

## Phase 2 process notes

- **Timebox hits.** None.
- **Bugs found by tests and fixed.**
  - xlrd's `CompDocError` on a corrupt `.xls` was not caught and would have crashed instead of returning `CORRUPT_FILE`.
  - Invoice-number scanning skipped the real number after a rejected "INVOICE Invoice" candidate.
  - Number grounding treated space-separated table columns as one number.
- **Scope kept.** The upload endpoint, the Celery processing task, job states, validation rules, embeddings and the 1,000-page benchmark are not part of Phase 2 and are not built.
- **Tooling.** A `ruff.toml` was added (line length 120). The formatter re-wrapped a few Phase 1 files; behaviour is unchanged. Dev-only fixture tools: `xlwt` (writes real `.xls`) and `msoffcrypto-tool` (writes a real encrypted `.xlsx`). Neither is in the runtime image.

## Phase 3 process notes

- **Timebox hits.** None.
- **Bugs found by tests and fixed.** None in application code. Test-side mistakes fixed: wrong request shape for line-item changes, a fake dispatcher that returned the same task id twice (caught by the unique constraint on `celery_task_id`).
- **Tooling.** The test container did not see `ruff.toml`, so earlier format checks inside it used the default line length. Fixed by mounting the file; only Phase 3 files needed reformatting.
- **Scope kept.** No frontend pages (Phase 4), no cross-verification, search or embeddings. No schema migration was needed.

## Phase 4 process notes

- **Timebox hits.** None.
- **Bugs found and fixed.**
  - Spreadsheet rows were grouped by invoice number across the whole sheet, which hid duplicates (ADR-038).
  - A ledger row matching its PDF invoice was flagged as a duplicate (ADR-037).
  - The first semantic query after a restart was slow while the model loaded (ADR-042).
  - The migration file had never been linted; ruff now covers it with line length relaxed for generated code.
- **Scope kept.** No dataset generator, evaluation or 1,000-page benchmark (Phase 5).

## Phase 5 process notes

- **Timebox hits.** None.
- **Bugs found and fixed.**
  - Reprocessing a document that had a one-sided verification result failed on the `has_side` check (migration 0002).
  - A repaired (truncated) PDF went to review with no reason given (ADR-049).
  - The evaluation script deleted documents before writing its results; results are now written first, and `--rescore` scores an earlier upload without new Groq calls.
- **Draft corrections before commit.** A claim that the whole document's page text is never held in memory (the invoice stage loads it), two extrapolated time estimates (removed, the rules forbid extrapolation), and a test-record line that hid one failing test.
- **Scope kept.** No new features. The Groq token-window state shared across jobs and processes is listed as an open issue, not built.

## Final wrap-up process notes

- **Timebox hits.** None. The Linux amd64 check was limited to what runs on this Mac: an emulated image build and the unit tests. The full stack was not run on amd64.
- **Bug found and fixed.** Below desktop width, `<main>` and the line-items `<fieldset>` grew to fit their widest table, so whole pages scrolled sideways (commit `ad4d218`). A headless browser check found it; the unit tests and the build checks could not.
- **Browser check kept outside the repo.** The headless Chromium script used a cached `playwright-core` from outside the project. Adding Playwright and a browser download to the frontend for one check was more than the wrap-up needed. Trade-off: the check is recorded with its output in `test_results.md`, but nobody can re-run it from the repo. The affected traceability rows say so.
- **Final audit generated from the traceability table.** `final_audit.md` has the columns the rules ask for and is generated from `traceability.md`, so the two cannot disagree. The open items are written by hand.
- **Draft corrections before commit.** The README said the evaluation uses about 40 Groq requests; the recorded run used 51. A draft test record gave a Groq request count for the browser check that was not measured; it was removed.
- **Scope kept.** No new features. Statuses changed only where a test or command was observed in the wrap-up.

## Frontend redesign process notes (2026-12-17)

- **Conflicts with CLAUDE.md, reported.** (1) Palette: the brief's navy and orange against "one restrained blue accent" (ADR-050). (2) The brief asked for all phases without stopping; the redesign was treated as one phase and reported at the end. (3) The brief asked for broad frontend tests; CLAUDE.md limits frontend unit tests to upload, correction and search. Unit tests stayed within that limit; the other pages are covered by the browser check script.
- **Inputs not found.** The brief names `docs/assessment.pdf`; the assessment is `../Ai_Engineer_Task.pdf` outside the repo and was read there. The IDLC screenshots mentioned in the brief were not provided. No Cottage logo file was provided, so the sidebar uses a text mark.
- **Bugs found and fixed.** A screen-reader-only label in a table header escaped the table's scroll box and widened `/documents` by 43 px at 390 px (fixed with `relative` on the table wrapper). Queued jobs showed a moving bar that implied progress; they now say "Waiting in queue".
- **Browser check moved into the repo.** `scripts/ui_interaction_check.js` replaces the one-off wrap-up check. Playwright is not added to `package.json`; the script header says how to install it. It writes to the local database (synthetic files only), as listed in its header.
- **Docker incident.** `docker compose up -d --build frontend` also tried to recreate the `migrate` service, hit a stale container name, and left backend and worker stopped. Recovered with `docker compose up -d --no-deps backend worker` after `migrate` exited 0; stats were unchanged. Afterwards only `docker compose build frontend && docker compose up -d --no-deps frontend` was used.
- **Scope kept.** No backend changes. Features the API does not support (delete, job cancel, sorting, date filters, sign-in) are left out and listed in `frontend-interaction-audit.md`.

## UI refinement process notes (2026-12-17)

- **Conflicts reported.** CLAUDE.md asks for "one restrained blue accent"; the brief fixes the navy and orange palette (kept, as in ADR-050). CLAUDE.md says to stop after each phase; the refinement was treated as one phase. CLAUDE.md limits frontend unit tests to upload, correction and search; one upload test was added, and everything else is covered by the browser scripts.
- **Missing inputs.** The brief refers to `docs/assessment.pdf` (the assessment is `../Ai_Engineer_Task.pdf`, outside the repo) and to three screenshots (current dashboard, target dashboard, collapsed-sidebar reference) that were not part of the request. The layout follows the brief's written measurements instead. No official logo file exists, so the brand mark is a Lucide icon and the favicon a simple navy and orange document mark.
- **Bugs the browser check found and fixed.** Overview tab title had no suffix (the root page shares the root layout's segment, where title templates do not apply). The value label above the tallest bar shrank it (bars 2.29:1 instead of 8:3). The donut legend wrapped under the ring at 1440 px, making the chart row 422 px tall. KPI labels and one usage label were cut off with an ellipsis at 1440 px.
- **Test script fixes.** The repo browser check expected the old 0 px sidebar and a toggle named "sidebar" on mobile; its KPI selector matched the whole grid after the card markup changed. Updated, then 25 of 25 passed.
- **Data written by the checks.** The regression run reused the earlier synthetic uploads; it added one verification run and one save-and-revert correction on synthetic invoice NW/26/6026.
- **Not done.** No date range or trend charts (no time-series endpoint). Findings rows do not filter Review by rule (no API filter).

