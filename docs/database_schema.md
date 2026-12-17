# Database schema

PostgreSQL 17 with pgvector 0.8.1. The schema is created only by Alembic (`backend/migrations/versions/`), never by `create_all()`. The models live in `backend/app/models/`. An e2e test compares the models with the migrated database and fails on any difference.

## Conventions

| Topic | Rule |
|---|---|
| Primary keys | `UUID` (`gen_random_uuid()`) for rows addressed by the API: documents, invoices, processing_jobs, verification_runs. `BIGINT GENERATED ALWAYS AS IDENTITY` for child rows. |
| Money | `NUMERIC(18,4)`: exact, and enough for 3-decimal currencies and fractional unit prices. Quantities are `NUMERIC(18,4)` too. |
| Uncertain values | Every extracted field is nullable. NULL means "not found or not certain", never a guess. |
| Status columns | `VARCHAR` with a CHECK constraint listing the allowed values (easier to change in a migration than a PG enum). |
| Timestamps | `TIMESTAMPTZ`, server default `now()`. `updated_at` is set by the ORM on update (no trigger). |
| Constraint names | Deterministic: `pk_`, `fk_`, `uq_`, `ck_`, `ix_` prefixes from a naming convention. |
| Deletes | Child rows cascade from their parent document or invoice. History rows that reference an optional object use `SET NULL`. |

## ER diagram

```mermaid
erDiagram
    documents ||--o{ document_pages : has
    documents ||--o{ invoices : contains
    documents ||--o{ processing_jobs : "processed by"
    documents ||--o{ processing_history : logs
    documents ||--o{ document_embeddings : "chunked into"
    documents ||--o{ validation_errors : "has (denormalized)"
    documents ||--o| documents : "duplicate of"
    invoices ||--o{ invoice_line_items : has
    invoices ||--o{ validation_errors : has
    invoices |o--o{ correction_history : "corrected by"
    documents ||--o{ correction_history : "keeps"
    invoice_line_items |o--o{ validation_errors : "refers to"
    invoice_line_items |o--o{ correction_history : "refers to"
    processing_jobs |o--o{ processing_history : emits
    documents ||--o{ verification_runs : "left side"
    documents ||--o{ verification_runs : "right side"
    verification_runs ||--o{ verification_results : produces
    invoices |o--o{ verification_results : "left match"
    invoices |o--o{ verification_results : "right match"

    documents {
        uuid id PK
        varchar original_filename
        text stored_path UK
        varchar file_type
        varchar mime_type
        bigint size_bytes
        varchar sha256
        uuid duplicate_of_document_id FK
        varchar status
        int page_count
        varchar error_code
        text error_message
        timestamptz created_at
        timestamptz updated_at
    }
    document_pages {
        bigint id PK
        uuid document_id FK
        int page_number
        varchar sheet_name
        varchar method
        text text
        int char_count
        numeric ocr_confidence
        int duration_ms
        varchar error_code
        text error_message
        tsvector text_search
        timestamptz created_at
    }
    invoices {
        uuid id PK
        uuid document_id FK
        int sequence_in_document
        int page_start
        int page_end
        varchar sheet_name
        int row_start
        int row_end
        varchar invoice_number
        varchar invoice_number_normalized
        date invoice_date
        varchar supplier_name
        varchar supplier_name_normalized
        varchar customer_name
        numeric subtotal
        numeric tax
        numeric total
        varchar currency
        jsonb field_evidence
        jsonb raw_extraction
        varchar extraction_method
        varchar llm_model
        varchar prompt_version
        varchar duplicate_key
        boolean requires_review
        int version
        timestamptz created_at
        timestamptz updated_at
    }
    invoice_line_items {
        bigint id PK
        uuid invoice_id FK
        int line_number
        text description
        numeric quantity
        numeric unit_price
        numeric amount
        int source_page
        varchar source_sheet
        int source_row
        timestamptz created_at
        timestamptz updated_at
    }
    validation_errors {
        bigint id PK
        uuid document_id FK
        uuid invoice_id FK
        bigint line_item_id FK
        varchar rule_code
        varchar severity
        varchar field
        text expected
        text actual
        text message
        timestamptz created_at
    }
    processing_jobs {
        uuid id PK
        uuid document_id FK
        varchar job_type
        varchar status
        varchar stage
        smallint progress_pct
        varchar idempotency_key
        varchar celery_task_id UK
        int attempts
        int max_attempts
        varchar error_code
        text error_message
        int llm_requests
        int llm_tokens_in
        int llm_tokens_out
        int llm_retries
        int llm_429_count
        timestamptz heartbeat_at
        timestamptz started_at
        timestamptz finished_at
        timestamptz created_at
        timestamptz updated_at
    }
    processing_history {
        bigint id PK
        uuid document_id FK
        uuid job_id FK
        varchar event
        varchar stage
        varchar from_status
        varchar to_status
        text message
        jsonb details
        timestamptz created_at
    }
    correction_history {
        bigint id PK
        uuid document_id FK
        uuid invoice_id FK
        varchar invoice_number
        bigint line_item_id FK
        varchar field_name
        text old_value
        text new_value
        varchar corrected_by
        text reason
        int invoice_version
        timestamptz created_at
    }
    document_embeddings {
        bigint id PK
        uuid document_id FK
        int page_number
        int chunk_index
        text content
        vector embedding
        varchar model_name
        timestamptz created_at
    }
    verification_runs {
        uuid id PK
        varchar kind
        varchar status
        uuid left_document_id FK
        uuid right_document_id FK
        jsonb config
        jsonb summary
        text error_message
        timestamptz finished_at
        timestamptz created_at
    }
    verification_results {
        bigint id PK
        uuid run_id FK
        varchar outcome
        uuid left_invoice_id FK
        uuid right_invoice_id FK
        numeric score
        jsonb score_breakdown
        jsonb discrepancies
        jsonb left_ref
        jsonb right_ref
        boolean requires_review
        timestamptz created_at
    }
```

## Tables

Notation: **NN** = NOT NULL. Every table has `created_at TIMESTAMPTZ NN default now()`. Tables marked *(mutable)* also have `updated_at`.

### documents *(mutable)*
One uploaded file.

| Column | Type | Notes |
|---|---|---|
| id | UUID PK | |
| original_filename | VARCHAR(255) NN | Sanitized display name, never used as a path |
| stored_path | TEXT NN, **unique** | Server-generated path under the upload dir |
| file_type | VARCHAR(8) NN | CHECK in (pdf, jpg, png, tiff, xlsx, xls, csv) |
| mime_type | VARCHAR(127) NN | Detected from content, not trusted from the client |
| size_bytes | BIGINT NN | CHECK ≥ 0 |
| sha256 | VARCHAR(64) NN | CHECK `^[0-9a-f]{64}$`; indexed for duplicate detection |
| duplicate_of_document_id | UUID FK → documents, SET NULL | Set when identical bytes were uploaded before |
| status | VARCHAR(20) NN default `queued` | CHECK in (queued, processing, completed, requires_review, failed) |
| page_count | INT | CHECK ≥ 0 |
| error_code, error_message | VARCHAR(64), TEXT | Document-level failure (corrupt, password-protected, unsupported) |

Indexes: `(status, created_at)` for the list and queue pages; `sha256`; `lower(original_filename)`; trigram GIN on `original_filename` for "contains" name filters (migration `0004`).
Lifecycle: status moves as in `architecture.md`. A re-upload of identical bytes creates a new row instead of being rejected, so each upload keeps its own history.

### document_pages
One PDF page, image frame or spreadsheet sheet, with its extracted text.

| Column | Type | Notes |
|---|---|---|
| id | BIGINT identity PK | |
| document_id | UUID FK → documents, CASCADE, NN | |
| page_number | INT NN | CHECK ≥ 1; **unique (document_id, page_number)** |
| sheet_name | VARCHAR(255) | Set for spreadsheets |
| method | VARCHAR(16) NN | CHECK in (digital, ocr, spreadsheet) |
| text | TEXT | NULL when extraction failed |
| char_count | INT NN default 0 | CHECK ≥ 0 |
| ocr_confidence | NUMERIC(5,4) | CHECK 0–1; NULL for digital pages |
| duration_ms | INT | CHECK ≥ 0 |
| error_code, error_message | | Page-level failure; other pages still proceed |
| text_search | TSVECTOR, generated stored | `to_tsvector('simple', coalesce(text,''))` |

Indexes: **GIN** on `text_search`.
Lifecycle: replaced as a set when a document is reprocessed.

### invoices *(mutable)*
One invoice found in a document. A document can hold many invoices, and an invoice can span pages (`page_start..page_end`) or spreadsheet rows (`sheet_name`, `row_start..row_end`).

| Column | Type | Notes |
|---|---|---|
| id | UUID PK | |
| document_id | UUID FK → documents, CASCADE, NN | |
| sequence_in_document | INT NN default 1 | Order within the document |
| page_start, page_end | INT | CHECK page_start ≥ 1, page_end ≥ page_start |
| sheet_name, row_start, row_end | | CHECK row_end ≥ row_start |
| invoice_number, invoice_date, supplier_name, customer_name | nullable | As extracted |
| invoice_number_normalized, supplier_name_normalized | nullable | For matching and duplicates |
| subtotal, tax, total | NUMERIC(18,4) | nullable |
| currency | VARCHAR(3) | CHECK `^[A-Z]{3}$` (ISO 4217 format) |
| field_evidence | JSONB | `{field: {page, snippet}}` |
| raw_extraction | JSONB | The validated LLM or column-mapping output, kept for audit |
| extraction_method, llm_model, prompt_version | | Provenance |
| duplicate_key | VARCHAR(512) | normalized supplier + number + total |
| requires_review | BOOLEAN NN default false | |
| version | INT NN default 1 | CHECK ≥ 1; optimistic lock for corrections |

Indexes: `document_id`; `invoice_number_normalized`; `supplier_name_normalized`; `lower(customer_name)`; trigram GIN on `invoice_number_normalized`, `supplier_name_normalized` and `customer_name` (migration `0004`); `invoice_date`; `currency`; `duplicate_key`; partial index on `requires_review WHERE requires_review` (the review queue is small, so the index stays small).
Not unique on `duplicate_key`: duplicates must be stored so they can be flagged, not rejected.

### invoice_line_items *(mutable)*

| Column | Type | Notes |
|---|---|---|
| id | BIGINT identity PK | |
| invoice_id | UUID FK → invoices, CASCADE, NN | |
| line_number | INT NN | CHECK ≥ 1; **unique (invoice_id, line_number)** |
| description | TEXT | |
| quantity, unit_price, amount | NUMERIC(18,4) | nullable |
| source_page / source_sheet / source_row | | Where the line came from |

### validation_errors
One result of one deterministic rule. Replaced as a set on each revalidation; the history of changes lives in `correction_history` and `processing_history`.

| Column | Type | Notes |
|---|---|---|
| id | BIGINT identity PK | |
| document_id | UUID FK → documents, CASCADE, NN | Denormalized for per-document listing |
| invoice_id | UUID FK → invoices, CASCADE, NN | |
| line_item_id | BIGINT FK → invoice_line_items, SET NULL | For line-level rules |
| rule_code | VARCHAR(64) NN | e.g. `TOTAL_MISMATCH` |
| severity | VARCHAR(10) NN | CHECK in (error, warning, info) |
| field, expected, actual | | Text renderings of the compared values |
| message | TEXT NN | Readable explanation |

Indexes: `invoice_id`; `(document_id, severity)`; `rule_code`.

### processing_jobs *(mutable)*

| Column | Type | Notes |
|---|---|---|
| id | UUID PK | |
| document_id | UUID FK → documents, CASCADE, NN | |
| job_type | VARCHAR(16) NN default `process` | CHECK in (process, reprocess, revalidate) |
| status | VARCHAR(20) NN default `queued` | Same values as documents.status |
| stage | VARCHAR(32) | e.g. extract_text, extract_fields, validate, embed |
| progress_pct | SMALLINT NN default 0 | CHECK 0–100 |
| idempotency_key | VARCHAR(128) NN | sha256 + stage |
| celery_task_id | VARCHAR(64) **unique** | |
| attempts / max_attempts | INT NN | CHECK 0 ≤ attempts ≤ max_attempts |
| error_code, error_message | | |
| llm_requests, llm_tokens_in, llm_tokens_out, llm_retries, llm_429_count | INT NN default 0 | CHECK ≥ 0; LLM usage per job |
| heartbeat_at, started_at, finished_at | TIMESTAMPTZ | Stale heartbeat = stuck job |

Indexes: `document_id`; `(status, heartbeat_at)` for the stuck-job sweep; **partial unique** `idempotency_key WHERE status IN ('queued','processing')`, so at most one active job per document and stage.

### processing_history
Append-only event log.

| Column | Type | Notes |
|---|---|---|
| id | BIGINT identity PK | |
| document_id | UUID FK → documents, CASCADE, NN | |
| job_id | UUID FK → processing_jobs, SET NULL | |
| event | VARCHAR(64) NN | e.g. `status_changed`, `stage_completed`, `correction_applied` |
| stage, from_status, to_status | | |
| message | TEXT | |
| details | JSONB | Counts and timings; never document content or secrets |

Indexes: `(document_id, created_at)`; `job_id`.

### correction_history
One row per corrected field. Rows belong to the document, so a forced reprocess, which replaces the invoices, keeps them (migration `0003`).

| Column | Type | Notes |
|---|---|---|
| id | BIGINT identity PK | |
| document_id | UUID FK → documents, CASCADE, NN | |
| invoice_id | UUID FK → invoices, SET NULL | NULL once the corrected invoice was replaced by a reprocess |
| invoice_number | VARCHAR(128) | The invoice number when the correction was made |
| line_item_id | BIGINT FK → invoice_line_items, SET NULL | For line-item edits |
| field_name | VARCHAR(64) NN | |
| old_value, new_value | TEXT | |
| corrected_by | VARCHAR(128) | Free-text label from the client. **Not an identity**: there is no auth. |
| reason | TEXT | |
| invoice_version | INT NN | The invoice version this correction produced |

Indexes: `(invoice_id, created_at)`; `(document_id, created_at)`.

### document_embeddings

| Column | Type | Notes |
|---|---|---|
| id | BIGINT identity PK | |
| document_id | UUID FK → documents, CASCADE, NN | |
| page_number | INT NN | CHECK ≥ 1 (sheet index for spreadsheets) |
| chunk_index | INT NN | CHECK ≥ 0 |
| content | TEXT NN | The chunk text returned with search hits |
| embedding | **vector(384)** NN | all-MiniLM-L6-v2 |
| model_name | VARCHAR(128) NN | Lets a model change coexist with old vectors |

Constraints: **unique (document_id, model_name, page_number, chunk_index)**. Index: **HNSW** `vector_cosine_ops`, m = 16, ef_construction = 64.

### verification_runs

| Column | Type | Notes |
|---|---|---|
| id | UUID PK | |
| kind | VARCHAR(20) NN | CHECK in (pdf_pdf, pdf_spreadsheet) |
| status | VARCHAR(20) NN default `queued` | CHECK in (queued, processing, completed, failed) |
| left_document_id, right_document_id | UUID FK → documents, CASCADE, NN | CHECK left ≠ right |
| config | JSONB NN | Weights and thresholds used, so old runs stay explainable after config changes |
| summary | JSONB | Counts per outcome |
| error_message | TEXT | |
| finished_at | TIMESTAMPTZ | |

Indexes: `left_document_id`; `right_document_id`.

### verification_results

| Column | Type | Notes |
|---|---|---|
| id | BIGINT identity PK | |
| run_id | UUID FK → verification_runs, CASCADE, NN | |
| outcome | VARCHAR(20) NN | CHECK in (matched, needs_review, unmatched_left, unmatched_right, duplicate_left, duplicate_right) |
| left_invoice_id, right_invoice_id | UUID FK → invoices, SET NULL | CHECK: at least one invoice id or one `*_ref` is set (migration 0002) |
| score | NUMERIC(5,4) | CHECK 0–1 |
| score_breakdown | JSONB | Per-signal contribution |
| discrepancies | JSONB | `[{field, left, right}]` |
| left_ref, right_ref | JSONB | `{document_id, page}` or `{document_id, sheet, row}`, frozen at run time |
| requires_review | BOOLEAN NN default false | |

Index: `(run_id, outcome)`.

## How the requirements are covered

| Requirement | Where |
|---|---|
| Several invoices per document | `invoices.document_id` + `sequence_in_document` |
| Invoices spanning pages | `invoices.page_start..page_end` |
| Page, sheet and row refs | `document_pages.page_number/sheet_name`, `invoices.sheet_name/row_*`, `invoice_line_items.source_*`, `verification_results.*_ref` |
| Duplicate detection | `documents.sha256` (same file), `invoices.duplicate_key` (same invoice) |
| Progress and history | `processing_jobs.progress_pct/stage/heartbeat_at`, `processing_history` |
| Correction history | `correction_history` + `invoices.version` |
| Reprocessing | new `processing_jobs` row (`job_type = reprocess`); partial unique index prevents two at once |
| Verification results | `verification_runs`, `verification_results` |
| Semantic search | `document_embeddings.embedding vector(384)` + HNSW |
| Keyword search | B-tree filter indexes + GIN full-text index |

No extra entities beyond the 11 required tables. Two additions are columns, not tables: `documents.duplicate_of_document_id` (links re-uploads) and `invoices.version` (safe concurrent corrections).

## Index choices and trade-offs

- **GIN on a generated `tsvector`.** The vector is computed once on write, so queries don't recompute it. The `simple` configuration skips stemming and stop words, which keeps invoice numbers and names intact (`INV-001` matches `inv-001`). The cost: English word variants ("invoiced" vs "invoice") don't match; semantic search covers that case.
- **HNSW vs IVFFlat.** HNSW was chosen: good recall without a training step, and it can be built on an empty table and grows with inserts. IVFFlat needs representative data before building lists and degrades as data drifts. HNSW costs more memory and slower inserts, which is acceptable at 10^3 to 10^5 chunks. `m = 16, ef_construction = 64` are pgvector's defaults; `hnsw.ef_search` can be raised per query for recall.
- **Expression indexes** on `lower(original_filename)` and `lower(customer_name)` support case-insensitive equality and prefix filters. The list filters search for substrings (`ILIKE '%term%'`), which only the `pg_trgm` GIN indexes from migration `0004` can serve.
- **Partial indexes** keep the review queue and the active-job uniqueness index small.

## Migrations

- One initial revision, `0001`. It creates the `vector` extension, all tables, constraints and indexes; downgrade drops them and the extension.
- `0002` (Phase 5) widens the `verification_results` side check. Reprocessing replaces a document's invoices, which sets the result's invoice id to NULL; the old check then rejected one-sided rows (unmatched, duplicate) and the reprocess failed. A frozen `left_ref`/`right_ref` now counts as the side. Downgrade deletes rows that rely on a ref alone, then restores the old check.
- Verified on a fresh database (Compose `migrate` service) and with upgrade → downgrade → re-upgrade on a disposable database (`tests/e2e/test_migration_cycle.py`).
- Run with `docker compose run --rm migrate` (see README). Creating the extension needs a privileged DB role.
