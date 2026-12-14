# AI-Powered Document Intelligence System: Engineering Rules

Context: job-recruitment technical assessment, 5-day deadline. Source of truth for scope is `../Ai_Engineer_Task.pdf` (outside the repo; never copy it into the repo). Priorities: correctness, reliability, security, maintainability, completeness. No overengineering.

## Working mode
- Work ONE phase at a time. At the end of each phase: run tests, then report (a) what was built, (b) test output actually observed, (c) open issues and assumptions. Then stop and wait for my go-ahead.
- Inspect existing files before modifying. Preserve working code.
- Record each significant decision in `docs/decisions.md` (decision, alternatives, trade-off, verification status).
- Never claim something was run, passed, installed or measured unless you ran it in this session and saw the output. If something can't run (no API key, no network), say so and mark it "not verified".
- Timebox: if a verification or install step blocks for more than ~20 minutes, document the blocker, pick the fallback, move on.
- Commits: small local commits with conventional messages at logical checkpoints (`chore: scaffold monorepo`, `feat(db): initial migration`). Never push. Before each commit check `git status` shows no secrets, `.env`, model weights, uploads or real documents.
- If a phase prompt and this file conflict: this file wins for rules, the phase prompt wins for that phase's scope. Report the conflict.

## Scope exclusions (list as known limitations, do not build)
Chatbot/RAG Q&A, agents/multi-agent, LangChain/LangGraph, auth/multi-tenancy/RBAC, paid APIs or cloud services, features not in the assessment.

## Skills
- Check that the `ui-ux-pro-max` and `unslop` skills are available. If either is missing, say so in the report and continue with the rules in this file. Do not pretend to apply a skill you can't load.
- `ui-ux-pro-max`: use for frontend layout, component, accessibility and interaction decisions. Constraints in this file override its style suggestions: white/neutral-gray surfaces, one restrained blue accent, compact tables, no gradients, glassmorphism, decorative illustrations or oversized rounded cards. If `reference/*.html` exists, it overrides the skill's palette and typography.
- `unslop`: apply to README, docs, UI copy, error messages and commit messages to remove generic AI phrasing. Do not use it on code, metrics, command output, or `ai_disclosure.md`. The AI disclosure must stay accurate and complete, not rewritten to read as human-written.

## Stack
- Frontend: Next.js (App Router), TypeScript, Tailwind, shadcn/ui, Lucide. API types generated from the backend OpenAPI schema (e.g. openapi-typescript); no hand-written duplicate types.
- Backend: Python 3.11+, FastAPI, Pydantic v2, SQLAlchemy 2.x, Alembic.
- Processing: PyMuPDF, OCR behind an `OcrEngine` interface (default PaddleOCR; fallback RapidOCR or Tesseract), pandas, openpyxl, xlrd, charset-normalizer, Pillow/OpenCV.
- AI: Groq official SDK behind an `LLMProvider` interface. Model name, timeouts, retry limits in env vars. Default `openai/gpt-oss-120b`. Verify availability on the free tier and strict `json_schema` support; if unsupported use JSON mode + Pydantic validation. Document what was verified.
- Embeddings: sentence-transformers `all-MiniLM-L6-v2`, local. pgvector in PostgreSQL, behind a `VectorStore` interface (pgvector is the only implementation; do not build others).
- Infra: PostgreSQL, Celery, Valkey (or Redis), local filesystem storage, Docker Compose. Model weights cached in a named volume. CPU-only PyTorch wheel in images. Backend and worker share one image with different commands.
- Tests: pytest, FastAPI TestClient; frontend tests for upload, correction and search flows only.
- Must run on macOS Apple Silicon and Linux. Pin versions after verifying compatibility (especially paddlepaddle on arm64). If PaddleOCR can't install or run reliably, switch the default to the fallback and document it. Only the selected OCR engine goes into `requirements.txt`.

## Architecture rules
- SOLID, separation of concerns, thin routers, logic in services, DB access in repositories.
- Layout: `backend/app/{api,core,models,schemas,repositories,services/{document_processing,extraction,validation,verification,search},workers,prompts}`, `backend/{migrations,tests/{unit,e2e}}`, `frontend/`, `datasets/`, `scripts/`, `docs/`, `storage/` (gitignored, bind-mounted for uploads).
- Config via env (`.env.example` committed, `.env` gitignored). No hardcoded keys, results or metrics.
- Structured JSON logging. Consistent error response schema. Pagination on all list endpoints.

## Task rules

### Document processing
- Formats: PDF, JPG/JPEG, PNG, TIFF (multi-frame), XLSX, XLS, CSV.
- Validate by extension, MIME and magic bytes. Configurable max size. Sanitize filenames, store under server-generated paths. SHA-256 on upload.
- PDF: page by page via PyMuPDF with bounded memory (never load a full 1,000-page PDF; stream pages, release after each, configurable batch size). Per page, decide digital text vs OCR with a documented heuristic (text length, text-area coverage, image-to-page ratio). Do not OCR pages with usable text. Support hybrid PDFs.
- Images: preprocessing (grayscale, deskew, denoise, contrast, upscale if low DPI) before OCR. Record OCR confidence per page.
- Excel/CSV: all sheets, preserve sheet name and row numbers, CSV encoding + delimiter detection. Corrupt, password-protected or unsupported files fail with a specific error code, never a crash.
- Persist per-page metadata: page number, method (digital/ocr/spreadsheet), char count, OCR confidence, duration, errors.

### Extraction
- Fields: invoice_number, invoice_date, supplier_name, customer_name, subtotal, tax, total, currency, line_items[{description, quantity, unit_price, amount}].
- Invoice boundary detection runs BEFORE the LLM, deterministic and heuristic (invoice-number patterns, "Invoice"/"Tax Invoice" headers, "Page x of y", supplier-header changes, total-line markers). LLM only as fallback for ambiguous page groups. Handle multi-invoice documents and invoices spanning pages.
- Never send a whole document to the LLM; one invoice-level unit (with page refs) per call.
- Structured JSON validated with Pydantic. Missing or uncertain fields are `null`, never guessed. Source evidence (page + snippet) per field where feasible.
- Spreadsheets/CSV: deterministic column mapping first (header synonyms). LLM only if mapping fails.
- Retries: bounded, exponential backoff with jitter; handle 429 (respect retry-after), timeouts, malformed JSON (one repair retry). Track token usage and request counts per job. Cache by hash of (normalized input + prompt version + model).
- Prompt-injection defense: document text in a delimited data block; system prompt says it is untrusted data; output schema-constrained; never follow instructions from document content. Include injection test cases.

### Validation (pure Python, Decimal only, no LLM)
- Rules: missing required fields; invalid numerics; invalid/ambiguous dates; qty x unit_price = amount; sum(line amounts) vs subtotal; subtotal + tax vs total; currency inconsistency; duplicates.
- Defaults (configurable): rounding tolerance 0.01; duplicate key = normalized supplier + normalized invoice number + total.
- Each result: rule code, severity, field, expected vs actual, readable message. Any error-severity result sets `requires_review`.

### Cross-verification
- PDF-to-PDF: match across documents; return duplicates, matches, missing-in-A/B, field discrepancies.
- PDF-to-Excel/CSV: weighted score (configurable): normalized invoice number exact 0.5, supplier fuzzy 0.2, date within N days 0.1, total within tolerance 0.2; auto-match threshold plus a review band. Return matched, unmatched (each side), duplicates, field-level discrepancies, source refs (document, page/sheet/row), review flags.

### Backend API and workers
- Endpoints: upload (multi), list (filter+pagination), detail, status/progress, invoices, validation errors, verify, keyword search, semantic search, manual correction (history + revalidation), reprocess failed, processing history, dashboard stats.
- Celery states: queued, processing, completed, requires_review, failed. Progress persisted in DB. Idempotent tasks (document hash + stage), bounded retries, stuck-job recovery after restart, duplicate-processing prevention.
- OpenAPI/Swagger on. CORS restricted via env.

### Database and search
- Normalized schema: documents, document_pages, invoices, invoice_line_items, validation_errors, processing_jobs, processing_history, correction_history, document_embeddings (vector(384)), verification_runs, verification_results. PKs, FKs, constraints, indexes, timestamps. NUMERIC for money. Alembic only, no `create_all()`.
- Keyword: filters for invoice number, supplier, customer, document name, date range, status, currency, plus Postgres full-text (tsvector + GIN) over extracted text.
- Semantic: chunk by page/segment with overlap, embed locally, pgvector HNSW or IVFFlat, return chunks with document + page refs and scores.

### Frontend
- Pages: Dashboard, Documents, Upload, Processing Queue, Document Details, Validation/Manual Review, Cross-Verification, Search, Processing History.
- Style: enterprise financial app. White/neutral-gray, one restrained blue accent, compact tables, subtle borders, consistent type scale, responsive, accessible. No gradients, glassmorphism, illustrations, decorative animation, oversized headings, excess badges or whitespace.
- If `reference/*.html` exists, convert it faithfully; otherwise build to the style above and say so in the report.
- Functional: drag-and-drop multi-upload, real backend progress (polling or SSE), filtering/pagination, editable invoice fields and line items, validation display, original document preview, correction + revalidation, reprocess, keyword and semantic search, verification results. All data from the API. No fabricated stats, progress or sample data. Clear loading/empty/error/success states.
- `NEXT_PUBLIC_API_URL` is baked at build time; document how it is passed (build arg) and how browser vs container-internal URLs differ.

### Security
Env-based secrets, server-side keys only, upload validation as above, parameterized queries, safe error messages (no stack traces or paths to clients), no sensitive data in logs, synthetic data only in the repo and to external APIs. Groq key: read only from the environment or gitignored `.env`; redact in all output and docs; when printing headers, print only `x-ratelimit-*`.

## Testing and evaluation
- pytest suites for every item in assessment Task 7. Markers and folders: `unit` (mocked) and `e2e` (real services). Mocked tests are never reported as end-to-end evidence.
- Synthetic dataset from a seeded script in `scripts/`. Includes multiple layouts, digital and scanned (noise/skew), missing fields, duplicates, arithmetic errors, multi-invoice and multi-page invoices, mismatched PDF-vs-Excel records, each with ground-truth JSON.
- Metrics (define every formula in `docs/evaluation_report.md`): field-level accuracy (per field and overall, normalization rules stated), line-item precision/recall/F1, processing time, avg time per page, document success/failure rate, validation precision/recall against injected errors, cross-verification accuracy, LLM usage (requests, tokens, retries, 429 count).
- Large-document benchmark: seeded ~1,000-page PDF (mixed digital/scanned). Benchmark the non-LLM pipeline end to end and record peak memory and time. Run LLM extraction only on invoice-level units within free-tier limits; report measured throughput and rate-limit behavior. No extrapolation.
- If an evaluation can't run: "NOT RUN: <reason>". Never write placeholder numbers.

## Docs
architecture.md (Mermaid), database_schema.md (Mermaid ER), api_documentation.md, evaluation_report.md, test_results.md (real command output), ai_prompts.md, ai_disclosure.md, demo_script.md (script + recording checklist; never claim a video exists), decisions.md, environment_report.md, traceability.md.
- `ai_disclosure.md` and the prompt log: only facts the repo supports. Mark "human verification: pending". I fill in my own prompts and review. Do not invent history.
- README: local setup end to end, Groq key setup, migrations, running the stack, running tests, reproducing dataset + evaluation.

## Definition of done
Final audit table: requirement | status | source files | tests | known limitations. Statuses: Done-verified, Done-unverified, Partial, Not done.