# Decision records

Each record lists the context, the choice, what else was considered, the trade-offs and how far the choice has been verified. "Verified" means a command was run in this repo and its output observed (see `test_results.md` and `environment_report.md`).

Index: [ADR-001](#adr-001-python-fastapi-backend) · [002](#adr-002-groq-free-tier-llm) · [003](#adr-003-ocr-engine-rapidocr-default) · [004](#adr-004-pymupdf-for-pdfs) · [005](#adr-005-deterministic-validation) · [006](#adr-006-postgresql--pgvector) · [007](#adr-007-local-embeddings) · [008](#adr-008-celery--valkey) · [009](#adr-009-local-filesystem-storage-bind-mount) · [010](#adr-010-docker-compose) · [011](#adr-011-page-level-and-invoice-level-processing) · [012](#adr-012-direct-sdk-no-langchainlanggraph) · [013](#adr-013-semantic-search-without-rag-generation) · [014](#adr-014-free-tier-rate-limit-handling) · [015](#adr-015-macos-arm64--docker-compatibility) · [016](#adr-016-schema-conventions) · [017](#adr-017-one-shot-migration-service) · [018](#adr-018-frontend-shell-and-generated-api-types) · [A](#assumptions) · [P1](#phase-1-process-notes)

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
- **Verification.** **NOT VERIFIED: GROQ_API_KEY is not configured.** The SDK installs and imports on macOS arm64 and Linux arm64. Model availability, strict `json_schema` support, the synthetic INV-001 extraction and free-tier status were not tested. If strict `json_schema` turns out unsupported, the fallback is JSON mode plus Pydantic validation.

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
- **Limitations.** Tested on one clean synthetic image only; scanned, skewed and noisy pages are evaluated in later phases. Linux amd64 not tested.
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

- **Choice.** Bounded retries with exponential backoff and jitter. On 429, respect `retry-after`. One repair retry for malformed JSON. A result cache keyed by hash(normalized input + prompt version + model). Per-job counters for requests, tokens, retries and 429s (columns already exist in `processing_jobs`).
- **Verification.** Design only (Phase 2). Rate-limit headers were not observed because no key was configured.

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
