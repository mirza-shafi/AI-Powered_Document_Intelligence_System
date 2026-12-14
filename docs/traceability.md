# Requirements traceability

Sources: **PDF** = the assessment brief (Task n, Deliverable n, or Scenario). **RULES** = `CLAUDE.md`. Statuses: Not done, Partial, Done-unverified, Done-verified. A status changes only when something was implemented, and Done-verified only when a test or command was observed passing (see `test_results.md`).

Status after Phase 1 (123 requirements): 23 Done-verified, 3 Done-unverified, 39 Partial, 58 Not done.

## Document processing (DOC)

| Requirement ID | Source | Requirement | Implementation Phase | Status | Source Files | Tests | Known Limitations |
|---|---|---|---|---|---|---|---|
| DOC-01 | PDF T1 | Accept multiple files per upload | 2 | Not done | | | |
| DOC-02 | PDF T1, RULES | Formats: PDF, JPG/JPEG, PNG, TIFF (multi-frame), XLSX, XLS, CSV | 2 | Partial | `models/enums.py` (`FILE_TYPES`), `models/document.py` CHECK | `test_migration_cycle.py` (rejects `exe`) | Only the DB constraint exists |
| DOC-03 | RULES | Validate extension, MIME, magic bytes; configurable max size | 2 | Partial | `core/config.py` (`MAX_UPLOAD_MB`) | `test_config.py` | Only the size setting exists |
| DOC-04 | RULES | Sanitize filenames; server-generated storage paths; SHA-256 on upload | 2 | Partial | `models/document.py` (`stored_path` unique, `sha256` CHECK) | `test_migration_cycle.py` | Schema only |
| DOC-05 | PDF T1 | Extract text from digital PDFs | 2 | Not done | | | PyMuPDF verified in spike only |
| DOC-06 | PDF T1, RULES | Multi-page PDFs page by page with bounded memory (~1,000 pages, batch size) | 2 | Not done | `core/config.py` (`PDF_BATCH_SIZE`) | | |
| DOC-07 | RULES | Per-page digital vs OCR heuristic; hybrid PDFs; don't OCR pages with usable text | 2 | Not done | | | |
| DOC-08 | PDF T1 | OCR for scanned documents and images | 2 | Partial | `services/document_processing/ocr.py` (`OcrEngine` interface) | `test_ocr_interface.py`; RapidOCR spike (env report §3) | Interface only; engine chosen, not wired |
| DOC-09 | PDF T1, RULES | Poor image quality: grayscale, deskew, denoise, contrast, upscale | 2 | Not done | | | |
| DOC-10 | RULES | Record OCR confidence per page | 2 | Partial | `document_pages.ocr_confidence` | `test_migration_cycle.py` (parity) | Schema only |
| DOC-11 | PDF T1, RULES | Parse spreadsheets: all sheets, keep sheet name and row numbers | 2 | Partial | `document_pages.sheet_name`, `invoices.sheet_name/row_*`, `invoice_line_items.source_*` | parity test | Schema only |
| DOC-12 | RULES | CSV encoding and delimiter detection | 2 | Not done | | | charset-normalizer pinned |
| DOC-13 | PDF T1, RULES | Corrupt / password-protected / unsupported files fail with a specific code, never a crash | 2 | Not done | `documents.error_code` | | |
| DOC-14 | RULES | Per-page metadata: page no., method, char count, OCR confidence, duration, errors | 2 | Partial | `models/document.py` (`DocumentPage`) | parity test | Schema only |

## AI extraction (EXT)

| Requirement ID | Source | Requirement | Implementation Phase | Status | Source Files | Tests | Known Limitations |
|---|---|---|---|---|---|---|---|
| EXT-01 | PDF T2 | Extract invoice no., date, supplier, customer, subtotal, tax, total, currency, line items | 2 | Partial | `models/invoice.py` (columns) | parity test | Schema only |
| EXT-02 | PDF T2, RULES | Structured JSON validated with Pydantic | 2 | Not done | | | |
| EXT-03 | PDF T2, RULES | Missing or uncertain values are null, never invented | 2 | Partial | all extracted columns nullable | parity test | Enforcement is in extraction logic, not built |
| EXT-04 | RULES | Groq SDK behind `LLMProvider`; model, timeout, retries from env | 2 | Partial | `core/config.py` (`GROQ_*`, `LLM_*`) | `test_config.py` | No provider code |
| EXT-05 | RULES | Verify `openai/gpt-oss-120b` availability and strict `json_schema` support | 1 | Not done | | | NOT VERIFIED: GROQ_API_KEY is not configured |
| EXT-06 | RULES | Deterministic invoice boundary detection before the LLM; LLM only for ambiguous groups | 2 | Not done | | | |
| EXT-07 | RULES | Multi-invoice documents; invoices spanning pages | 2 | Partial | `invoices.sequence_in_document`, `page_start/page_end` | `test_migration_cycle.py` (page range CHECK) | Schema only |
| EXT-08 | RULES | One invoice-level unit per LLM call, never a whole document | 2 | Not done | | | |
| EXT-09 | RULES | Source evidence (page + snippet) per field | 2 | Partial | `invoices.field_evidence` | parity test | Schema only |
| EXT-10 | RULES | Spreadsheets: header-synonym column mapping first, LLM only if mapping fails | 2 | Not done | | | |
| EXT-11 | RULES | Bounded retries, backoff + jitter, 429 retry-after, timeouts, one JSON repair retry | 2 | Not done | | | |
| EXT-12 | RULES | Track tokens and request counts per job | 2 | Partial | `processing_jobs.llm_*` | parity test | Schema only |
| EXT-13 | RULES | Cache by hash(input + prompt version + model) | 2 | Not done | | | |
| EXT-14 | RULES | Prompt-injection defense (delimited data, untrusted-data system prompt, schema output) + tests | 2 | Not done | | | |

## Validation (VAL)

| Requirement ID | Source | Requirement | Implementation Phase | Status | Source Files | Tests | Known Limitations |
|---|---|---|---|---|---|---|---|
| VAL-01 | PDF T3 | Missing required fields | 3 | Not done | | | |
| VAL-02 | PDF T3 | Incorrect numeric values | 3 | Not done | | | |
| VAL-03 | RULES | Invalid / ambiguous dates | 3 | Not done | | | |
| VAL-04 | PDF T3 | Line items: qty x unit price = amount; sum of lines vs subtotal | 3 | Not done | | | |
| VAL-05 | PDF T3 | Subtotal + tax vs total | 3 | Not done | | | |
| VAL-06 | RULES | Currency inconsistency | 3 | Not done | | | |
| VAL-07 | PDF T3, RULES | Duplicate invoices (normalized supplier + number + total) | 3 | Partial | `invoices.duplicate_key` + index | parity test | Schema only |
| VAL-08 | PDF T3, RULES | Flag records for manual review (any error-severity result) | 3 | Partial | `invoices.requires_review`, partial index | parity test | Schema only |
| VAL-09 | RULES | Result fields: rule code, severity, field, expected vs actual, message | 3 | Partial | `models/invoice.py` (`ValidationError`) | parity test | Schema only |
| VAL-10 | RULES | Pure Python, Decimal only, no LLM; tolerance configurable | 3 | Partial | `core/config.py` (`VALIDATION_ROUNDING_TOLERANCE`) | `test_config.py` | Config only |

## Cross-verification (VER)

| Requirement ID | Source | Requirement | Implementation Phase | Status | Source Files | Tests | Known Limitations |
|---|---|---|---|---|---|---|---|
| VER-01 | PDF Scenario, RULES | PDF-to-PDF: duplicates, matches, missing in A/B, field discrepancies | 4 | Not done | `models/verification.py` (storage) | | |
| VER-02 | PDF Scenario, RULES | PDF-to-Excel/CSV weighted match score (0.5 / 0.2 / 0.1 / 0.2), configurable | 4 | Partial | `core/config.py` (`VERIFY_*`, weights must sum to 1) | `test_config.py` | Config only |
| VER-03 | RULES | Auto-match threshold and review band | 4 | Partial | `core/config.py` | `test_config.py` | Config only |
| VER-04 | RULES | Output: matched, unmatched per side, duplicates, discrepancies, source refs, review flags | 4 | Not done | `verification_results` columns | | |

## Backend API and workers (API)

| Requirement ID | Source | Requirement | Implementation Phase | Status | Source Files | Tests | Known Limitations |
|---|---|---|---|---|---|---|---|
| API-01 | PDF T4 | Upload endpoint (multiple files) | 2 | Not done | | | |
| API-02 | PDF T4 | Processing status / progress endpoint | 2 | Not done | | | |
| API-03 | PDF T4 | Extracted results endpoints (detail, invoices, validation errors) | 3 | Not done | | | |
| API-04 | PDF T4 | Document search endpoints (keyword, semantic) | 4 | Not done | | | |
| API-05 | PDF T4 | Manual correction endpoint with history and revalidation | 3 | Not done | | | |
| API-06 | PDF T4 | Reprocess failed jobs | 3 | Not done | | | |
| API-07 | RULES | List with filters + pagination; processing history; dashboard stats; verify endpoint | 3–4 | Not done | | | |
| API-08 | PDF T4 | Background processing for OCR and AI | 2 | Partial | `workers/celery_app.py`, `workers/tasks.py` | `test_worker_executes_smoke_task` | Smoke task only |
| API-09 | RULES | Celery states queued/processing/completed/requires_review/failed; progress in DB | 2 | Partial | `processing_jobs` CHECKs | parity test | Schema only |
| API-10 | RULES | Idempotent tasks, bounded retries, stuck-job recovery, duplicate-processing prevention | 2 | Partial | partial unique index, `heartbeat_at`, `acks_late` | parity test | No task logic |
| API-11 | RULES | OpenAPI / Swagger enabled | 1 | Done-verified | `main.py` | `test_openapi_lists_health_routes`; `/docs` 200 | |
| API-12 | RULES | Consistent error response schema | 1 | Done-verified | `core/errors.py`, `schemas/errors.py` | `test_not_found_uses_error_schema`, `test_unhandled_error_is_generic` | |
| API-13 | Phase 1 | `GET /health` liveness | 1 | Done-verified | `api/routes/health.py` | `test_health_ok_with_security_headers`; curl 200 | |
| API-14 | Phase 1 | Readiness with real DB, pgvector, queue and storage checks | 1 | Done-verified | `services/health.py` | `test_readiness_with_real_dependencies`, `test_ready_reports_503_*`; curl 200 | |
| API-15 | RULES | Thin routers, services, repositories (layering) | 1+ | Done-unverified | `backend/app/{api,services,repositories}` | | Repositories empty until Phase 2 |
| API-16 | RULES | Structured JSON logging | 1 | Done-verified | `core/logging.py` | worker and API logs observed as JSON (`test_results.md`) | |

## Database and search (DB, SRC)

| Requirement ID | Source | Requirement | Implementation Phase | Status | Source Files | Tests | Known Limitations |
|---|---|---|---|---|---|---|---|
| DB-01 | PDF T5, RULES | Store document metadata, extracted text, structured results, validation errors, processing history (11 tables) | 1 | Done-verified | `models/*.py`, `migrations/versions/0001_initial_schema.py` | `test_required_tables_exist`, `test_upgrade_matches_models_and_constraints_hold` | |
| DB-02 | RULES | PKs, FKs, constraints, indexes, timestamps; NUMERIC for money | 1 | Done-verified | same | parity test + CHECK rejection tests | |
| DB-03 | RULES | Alembic only, no `create_all()` | 1 | Done-verified | `migrations/` | `test_database_is_at_migration_head`, `test_downgrade_and_reupgrade` | |
| DB-04 | Phase 1 | Schema documented with Mermaid ER diagram | 1 | Done-verified | `docs/database_schema.md` | Mermaid CLI render (`test_results.md`) | |
| SRC-01 | PDF T5, RULES | Keyword filtering: invoice no., supplier, customer, doc name, date range, status, currency | 4 | Partial | B-tree / expression indexes | `test_search_indexes_exist` (GIN) | Indexes only |
| SRC-02 | RULES | Postgres full-text (tsvector + GIN) over extracted text | 4 | Partial | `document_pages.text_search` | FTS query in `test_migration_cycle.py` | No API |
| SRC-03 | PDF T5, RULES | Semantic search: chunk with overlap, local embeddings, pgvector, refs + scores | 4 | Partial | `document_embeddings`, HNSW index | `test_embedding_column_is_vector_384`, cosine query | No service |
| SRC-04 | RULES | `VectorStore` interface, pgvector the only implementation | 4 | Not done | | | Design in `architecture.md` |
| SRC-05 | RULES | Local embeddings `all-MiniLM-L6-v2` | 4 | Partial | `EMBEDDING_MODEL`, `model_cache` volume | env report §4 (dim 384, cache) | Spike only |

## Frontend (UI)

| Requirement ID | Source | Requirement | Implementation Phase | Status | Source Files | Tests | Known Limitations |
|---|---|---|---|---|---|---|---|
| UI-01 | PDF T6, RULES | Next.js App Router, TypeScript, Tailwind, shadcn/ui, Lucide | 1 | Done-verified | `frontend/` | lint, typecheck, build | |
| UI-02 | RULES | 9 pages: Dashboard, Documents, Upload, Queue, Details, Review, Cross-Verification, Search, History | 1 → 2–4 | Partial | `frontend/src/app/**/page.tsx` | each route returns 200 | Placeholders only |
| UI-03 | PDF T6 | Upload multiple documents (drag and drop) | 2 | Not done | | | |
| UI-04 | PDF T6 | Monitor progress (real backend progress) | 2 | Not done | | | |
| UI-05 | PDF T6 | Inspect extracted information; original document preview | 3 | Not done | | | |
| UI-06 | PDF T6 | Review validation errors | 3 | Not done | | | |
| UI-07 | PDF T6 | Correct values (fields and line items) + revalidation | 3 | Not done | | | |
| UI-08 | PDF T6 | Search processed documents (keyword + semantic) | 4 | Not done | | | |
| UI-09 | RULES | Verification results; reprocess; filtering and pagination | 4 | Not done | | | |
| UI-10 | RULES | API types generated from OpenAPI, no hand-written duplicates | 1 | Done-verified | `scripts/export_openapi.py`, `src/lib/api/schema.d.ts`, `package.json` (`gen:api`, `check:api`) | `npm run check:api` | |
| UI-11 | RULES | `NEXT_PUBLIC_API_URL` as build arg; browser vs container URL documented | 1 | Done-unverified | `frontend/Dockerfile`, `docker-compose.yml`, README | | No page calls the API yet |
| UI-12 | RULES | Enterprise style; no fake data; honest loading/empty/error states | 1 → 2–4 | Partial | `globals.css`, `page-placeholder.tsx` | | Bare shell by agreement |
| UI-13 | RULES | Use `reference/*.html` if present | 1 | Done-verified | n/a | Folder absent (checked) | No reference provided; CLAUDE.md style used |

## Security (SEC)

| Requirement ID | Source | Requirement | Implementation Phase | Status | Source Files | Tests | Known Limitations |
|---|---|---|---|---|---|---|---|
| SEC-01 | PDF, RULES | Env-based secrets, no hardcoded keys, `.env` gitignored | 1 | Done-verified | `core/config.py`, `.env.example`, `.gitignore` | `test_groq_key_is_never_rendered`; `git check-ignore .env` | |
| SEC-02 | RULES | CORS restricted via env | 1 | Done-verified | `main.py`, `core/config.py` | `test_cors_allows_only_configured_origin`, `test_wildcard_cors_rejected` | |
| SEC-03 | RULES | Safe error messages (no traces or paths to clients) | 1 | Done-verified | `core/errors.py` | `test_unhandled_error_is_generic` | |
| SEC-04 | RULES | Non-root containers, service isolation, internal DB/queue | 1 | Done-verified | Dockerfiles, compose `data` network `internal: true` | `id` in containers; `ps` shows no published db/valkey ports | |
| SEC-05 | RULES | Parameterized DB access | 1+ | Partial | SQLAlchemy; no raw user input in SQL | | No user-facing queries yet |
| SEC-06 | RULES | No sensitive data in logs (path only, no query strings or bodies) | 1 | Done-unverified | `main.py` request log, `SecretStr` key | | Reviewed, not tested by a log-scraping test |
| SEC-07 | RULES | Groq key redacted everywhere; print only `x-ratelimit-*` headers | 1+ | Partial | `SecretStr` | `test_groq_key_is_never_rendered` | No Groq calls yet |
| SEC-08 | RULES | Upload validation (see DOC-03, DOC-04) | 2 | Not done | | | |
| SEC-09 | RULES | Prompt-injection defense (see EXT-14) | 2 | Not done | | | |
| SEC-10 | RULES | Synthetic data only in repo and to external APIs | all | Done-verified | `.gitignore` (`real_documents/`, `storage/*`) | `git status` checks before commits | |
| SEC-11 | RULES | Security headers on API and frontend | 1 | Done-verified | `main.py`, `next.config.ts` | `test_health_ok_with_security_headers`; curl headers | |
| SEC-12 | RULES | Auth, RBAC, multi-tenancy excluded | n/a | Not done | | | Known limitation, by rule |

## Testing and evaluation (TST, PERF)

| Requirement ID | Source | Requirement | Implementation Phase | Status | Source Files | Tests | Known Limitations |
|---|---|---|---|---|---|---|---|
| TST-01 | RULES | pytest with `unit` and `e2e` markers matching folders; real Postgres, never SQLite | 1 | Done-verified | `pytest.ini`, `tests/` | `pytest -m unit` 18 passed; `-m e2e` 10 passed | |
| TST-02 | PDF T7 | Tests: document processing | 2 | Not done | | | |
| TST-03 | PDF T7 | Tests: OCR | 2 | Not done | | | |
| TST-04 | PDF T7 | Tests: spreadsheet parsing | 2 | Not done | | | |
| TST-05 | PDF T7 | Tests: AI extraction (incl. prompt injection) | 2 | Not done | | | |
| TST-06 | PDF T7 | Tests: validation | 3 | Not done | | | |
| TST-07 | PDF T7 | Tests: API endpoints | 1 → 2–4 | Partial | `tests/unit/test_app.py`, `tests/e2e/test_services.py` | 28 passed | Health and readiness only |
| TST-08 | PDF T7 | Tests: failure scenarios | 1 → 2–4 | Partial | readiness 503, generic 500, CHECK rejections | 28 passed | Infra failures only |
| TST-09 | RULES | Frontend tests for upload, correction and search flows | 2–4 | Not done | | | |
| TST-10 | RULES | Seeded synthetic dataset with ground truth (layouts, scanned, errors, duplicates, multi-invoice, mismatches) | 5 | Not done | | | |
| PERF-01 | PDF T7 | Measured extraction accuracy (field-level, line-item P/R/F1) | 5 | Not done | `docs/evaluation_report.md` (formulas) | | NOT RUN |
| PERF-02 | PDF T7 | Processing time; average time per page | 5 | Not done | | | NOT RUN |
| PERF-03 | PDF T7 | Document success rate and failure rate | 5 | Not done | | | NOT RUN |
| PERF-04 | RULES | Validation P/R; cross-verification accuracy; LLM usage stats | 5 | Not done | | | NOT RUN |
| PERF-05 | RULES | ~1,000-page benchmark: time and peak memory (non-LLM); measured LLM throughput | 5 | Not done | | | NOT RUN |
| PERF-06 | PDF | Smooth performance, speed, scalability, reliability | all | Not done | | | Judged at the end |

## Deliverables (DEL)

| Requirement ID | Source | Requirement | Implementation Phase | Status | Source Files | Tests | Known Limitations |
|---|---|---|---|---|---|---|---|
| DEL-01 | PDF D1 | Git repository with source code | 1+ | Partial | local repo, conventional commits | `git log` | Local only, never pushed (by rule) |
| DEL-02 | PDF D2 | README and setup instructions | 1+ | Partial | `README.md` | Commands in it were run | Grows each phase |
| DEL-03 | PDF D3 | Architecture diagram and database schema | 1 | Done-verified | `docs/architecture.md`, `docs/database_schema.md` | Mermaid CLI renders all 6 diagrams | Future parts marked [planned] |
| DEL-04 | PDF D4 | Working backend API and frontend | 1 → 4 | Partial | `backend/`, `frontend/` | stack healthy, 28 tests | Foundation only |
| DEL-05 | PDF D5 | PDF, image, Excel and CSV pipelines | 2 | Not done | | | |
| DEL-06 | PDF D6 | Automated tests and test results | 1+ | Partial | `backend/tests`, `docs/test_results.md` | 28 passed | |
| DEL-07 | PDF D7 | Evaluation report with measured metrics | 5 | Not done | `docs/evaluation_report.md` | | NOT RUN: Phase 1 foundation only |
| DEL-08 | PDF D8 | Recorded walkthrough | 5 | Not done | `docs/demo_script.md` | | Human task; no video exists |
| DEL-09 | PDF D9 | AI prompts and AI-assistance disclosure | 1+ | Partial | `docs/ai_prompts.md`, `docs/ai_disclosure.md` | | Human verification pending |

## Rules-file process requirements (RULES)

| Requirement ID | Source | Requirement | Implementation Phase | Status | Source Files | Tests | Known Limitations |
|---|---|---|---|---|---|---|---|
| DEL-10 | RULES | Docker Compose stack with health checks; backend and worker share one image; model weights cached in a volume; CPU-only torch | 1 | Done-verified | `docker-compose.yml`, `backend/Dockerfile` | `compose ps` all healthy; `torch 2.15.0+cpu`; cached second embedding load | |
| DEL-11 | RULES | Runs on macOS Apple Silicon and Linux | 1 | Partial | env report | macOS arm64 + Linux arm64 verified | Linux amd64 unverified |
| DEL-12 | RULES | Versions pinned after verifying compatibility; only the selected OCR engine in requirements | 1 | Done-verified | `requirements.in/.txt` | env report §2–3 | |
| DEL-13 | RULES | Decisions recorded with alternatives, trade-offs, verification | 1+ | Done-verified | `docs/decisions.md` | n/a (document) | |
| DEL-14 | RULES | Docs set (architecture, schema, API, evaluation, test results, prompts, disclosure, demo, decisions, environment, traceability) | 1 | Partial | `docs/` | | Future-phase docs are structure only |
| DEL-15 | RULES | Final audit table with statuses | 5 | Not done | | | |
