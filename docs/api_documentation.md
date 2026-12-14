# API documentation

The live, authoritative reference is the OpenAPI schema served by the backend:

- Swagger UI: `http://localhost:8000/docs`
- ReDoc: `http://localhost:8000/redoc`
- JSON: `http://localhost:8000/openapi.json` (a copy is committed as `frontend/openapi.json`; frontend types are generated from it)

## Conventions

- JSON in and out, except upload (multipart) and the original-file download.
- Lists are paginated: `?page=1&page_size=25`. `page_size` is capped at `API_MAX_PAGE_SIZE` (default 100); values over 1000 are rejected with 422. Lists return `{"items": [...], "total": n, "page": p, "page_size": s}`.
- Error codes are UPPER_SNAKE_CASE everywhere: request errors, document `error_code` values and validation `rule_code` values.
- Money is a decimal string with four places (`"110.0000"`, NUMERIC(18,4)). Send amounts as strings, not floats.
- Every response carries `X-Request-ID`. A client may send its own (8–64 characters of `A-Z a-z 0-9 . _ -`); anything else is replaced.
- Errors always use this shape:

```json
{"error": {"code": "NOT_FOUND", "message": "Not Found", "request_id": "f64d8e67...", "details": []}}
```

For `VALIDATION_ERROR` (422), `details` lists `{loc, msg}` without echoing the rejected input. `UPLOAD_REJECTED` lists `{filename, code, message}` per file. 500 responses are always `INTERNAL_ERROR` with a generic message; the cause is in the server log under the same `request_id`.

## Health

### `GET /health`: liveness
Does not touch dependencies.

```
200 {"status": "ok"}
```

### `GET /ready`: readiness
Runs real checks: `SELECT 1` on PostgreSQL, presence of the `vector` extension, `PING` to Valkey, and a write-and-delete of a temp file in the upload directory.

```
200 {"status": "ready",     "checks": {"database": "ok", "pgvector": "ok", "queue": "ok",   "storage": "ok"}}
503 {"status": "not_ready", "checks": {"database": "ok", "pgvector": "ok", "queue": "fail", "storage": "ok"}}
```

Failure reasons are logged server-side, not returned.

## Documents

### `POST /api/v1/documents`: upload
Multipart form with one or more `files` fields (at most `MAX_FILES_PER_UPLOAD`, default 20). Each file is checked by extension, declared MIME type and magic bytes, streamed to disk with a size cap (`MAX_UPLOAD_MB`), and hashed (SHA-256). Each accepted file gets a document and a queued job.

Before the body is read, the request must carry `Content-Length` (411 `LENGTH_REQUIRED` otherwise) and stay under `MAX_UPLOAD_MB x MAX_FILES_PER_UPLOAD + 1 MB` (413 `PAYLOAD_TOO_LARGE`).

```
201 {"items": [
       {"filename": "batch.csv", "accepted": true, "document_id": "…", "job_id": "…", "status": "queued",
        "duplicate_of_document_id": null, "error": null},
       {"filename": "evil.exe", "accepted": false, "error": {"code": "UNSUPPORTED_FILE_TYPE", "message": "…"}}],
     "accepted": 1, "rejected": 1}
400 TOO_MANY_FILES | UPLOAD_REJECTED (no file accepted; per-file reasons in details)
```

`duplicate_of_document_id` is set when identical bytes were uploaded before. The file is still processed; duplicate invoices are reported by validation.

### `GET /api/v1/documents`: list
Filters: `status` (queued, processing, completed, requires_review, failed), `file_type` (pdf, jpg, png, tiff, xlsx, xls, csv), `filename` (case-insensitive substring; `%` and `_` are literal). Newest first.

### `GET /api/v1/documents/{id}`: detail
Document fields, per-page metadata (`page_number`, `sheet_name`, `method` digital/ocr/spreadsheet, `char_count`, `ocr_confidence`, `duration_ms`, page error), `latest_job`, `invoice_count`, `invoices_requiring_review`, `validation_error_count`.

### `GET /api/v1/documents/{id}/status`: progress
```
200 {"document_id": "…", "status": "processing", "progress_pct": 42, "stage": "extract_text", "job": {…}}
```
Stages: `queued`, `starting`, `extract_text` (5–60%, per page for PDFs), `extract_invoices` (60%), `validate` (90%), `done` (100%). The job carries `attempts`, `max_attempts`, `heartbeat_at`, error fields and LLM usage (`llm_requests`, `llm_tokens_in`, `llm_tokens_out`, `llm_retries`, `llm_429_count`).

### `GET /api/v1/documents/{id}/pages/{n}`: page text
Page metadata plus the extracted `text`. 404 if the page does not exist.

### `GET /api/v1/documents/{id}/invoices`: invoices
All invoices of the document, in document order, with `line_items`, `validation_errors`, `review_reasons`, `requires_review` and `version` (for corrections).

### `GET /api/v1/documents/{id}/validation-errors`: validation results
Paginated. Filter `severity` (error, warning, info). Each row: `rule_code`, `severity`, `field`, `expected`, `actual`, `message`, `invoice_id`, `line_item_id`.

### `GET /api/v1/documents/{id}/history`: processing history
Paginated, oldest first. Events: `job_queued`, `job_started`, `stage_started`, `stage_completed` (with counts, durations and LLM usage in `details`), `job_retry_scheduled`, `job_completed`, `job_requires_review`, `job_failed`, `invoice_corrected`.

### `GET /api/v1/documents/{id}/file`: original file
Served inline for preview with its own restrictive CSP (`default-src 'none'`, `frame-ancestors` limited to `CORS_ORIGINS`), `nosniff` and `Cache-Control: private`. 410 `FILE_MISSING` if the stored file is gone. Embedding in the frontend is not yet verified in a browser.

### `POST /api/v1/documents/{id}/reprocess[?force=true]`: reprocess
Queues a new job and returns it (202).

| Situation | Without `force` | With `force=true` |
|---|---|---|
| queued or processing | 409 `JOB_ACTIVE` | 409 `JOB_ACTIVE` |
| failed or requires_review, no corrections | 202 | 202 |
| completed | 409 `NOT_REPROCESSABLE` | 202 |
| has manual corrections | 409 `CORRECTIONS_EXIST` | 202; corrections are discarded with the old invoices |

## Invoices

### `GET /api/v1/invoices/{id}`
One invoice, same shape as in the document's invoice list.

### `PATCH /api/v1/invoices/{id}`: manual correction
```json
{"version": 3,
 "changes": {"total": "110.00", "currency": "USD"},
 "line_items": [
   {"id": 41, "amount": "50.00"},
   {"description": "Toner", "quantity": "1", "unit_price": "50.00", "amount": "50.00"},
   {"id": 42, "delete": true}],
 "corrected_by": "reviewer-1",
 "reason": "Total misread"}
```
Only fields present in `changes` are changed; `null` clears a field. A line with `id` is updated or deleted; a line without `id` is added. Unknown fields are rejected (422). Every changed value is written to correction history; the invoice is revalidated, `version` goes up by one, and the document moves to `completed` when no invoice needs review anymore.

Errors: 409 `VERSION_CONFLICT` (someone else saved first; reload), 409 `DOCUMENT_BUSY` (a job is running), 422 `LINE_ITEM_NOT_FOUND`, 422 `NO_CHANGES`.

### `GET /api/v1/invoices/{id}/corrections`
Paginated history: `field_name` (`total`, `line_items[2].amount`, …), `old_value`, `new_value`, `corrected_by`, `reason`, `invoice_version`, `created_at`.

## Jobs and dashboard

### `GET /api/v1/jobs`
Paginated processing queue, newest first. Filters `status`, `document_id`. Each item includes `document_filename`.

### `GET /api/v1/stats`
Counts straight from the database: documents total and by status, pages total and by method, invoices total and requiring review, validation errors by rule, active and failed jobs, and LLM requests, tokens and 429s summed over jobs.

## Validation rule codes

| Code | Severity | Meaning |
|---|---|---|
| `MISSING_FIELD` | error for invoice number, date, supplier, total; warning for customer, subtotal, tax, currency | Field not found |
| `VALUE_NOT_IN_SOURCE` | error | Extraction returned a value not printed in the document; it was discarded |
| `INVALID_NUMERIC` | error | Amount printed but not parseable |
| `INVALID_DATE` / `AMBIGUOUS_DATE` | error | Date not parseable, or readable as both day/month and month/day |
| `INVALID_CURRENCY` | error | Not an ISO 4217 code |
| `FUTURE_DATE` / `IMPLAUSIBLE_DATE` | warning | More than a day ahead / before 2000 |
| `NEGATIVE_AMOUNT`, `TAX_EXCEEDS_SUBTOTAL` | warning | Possible credit note or misread |
| `LINE_AMOUNT_MISSING` | warning | Line has quantity or price but no amount |
| `LINE_AMOUNT_MISMATCH` | error | quantity x unit price differs from amount by more than the tolerance |
| `SUBTOTAL_MISMATCH` | error | Sum of line amounts differs from subtotal |
| `TOTAL_MISMATCH` | error | subtotal + tax (or lines + tax when no subtotal) differs from total |
| `CURRENCY_INCONSISTENT` | warning | Other invoices in the same document use another currency |
| `DUPLICATE_INVOICE` | error | Same duplicate key as an invoice stored earlier |
| `EXTRACTION_NEEDS_REVIEW` | error | Extraction flagged the invoice (truncated input, unclear boundary, uncertain fields) |

Tolerance: `VALIDATION_ROUNDING_TOLERANCE` (default 0.01). Duplicate key: `DUPLICATE_KEY_FIELDS` (default supplier, invoice_number, total; normalized). Any error-severity result sets `requires_review`.

## Not implemented yet

Cross-verification, keyword search and semantic search (Phase 4).
