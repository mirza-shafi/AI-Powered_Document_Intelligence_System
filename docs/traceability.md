# Requirements traceability

Sources: **PDF** = the assessment brief (Task n, Deliverable n, or Scenario). **RULES** = `CLAUDE.md`. Statuses: Not done, Partial, Done-unverified, Done-verified. A status changes only when something was implemented, and Done-verified only when a test or command was observed passing (see `test_results.md`).

Status after the UI refinement (125 requirements): 118 Done-verified, 1 Done-unverified, 4 Partial, 2 Not done. Final audit: [final_audit.md](final_audit.md). Control-level detail: [frontend-interaction-audit.md](frontend-interaction-audit.md). (After the frontend redesign: 117, 1, 4, 2 of 124. After the final wrap-up: 116, 1, 4, 2 of 123. After Phase 5: 106, 8, 5, 4. After Phase 4: 97, 7, 8, 11. After Phase 3: 80, 2, 18, 23. After Phase 2: 55, 3, 27, 38. After Phase 1: 23, 3, 39, 58.)

## Document processing (DOC)

| Requirement ID | Source | Requirement | Implementation Phase | Status | Source Files | Tests | Known Limitations |
|---|---|---|---|---|---|---|---|
| DOC-01 | PDF T1 | Accept multiple files per upload | 3 | Done-verified | `api/routes/documents.py` (`POST /api/v1/documents`), ADR-033 | `test_upload_mixed_batch_accepts_valid_rejects_invalid`, `test_upload_too_many_files`; live run (2 files) | Max `MAX_FILES_PER_UPLOAD` per request |
| DOC-02 | PDF T1, RULES | Formats: PDF, JPG/JPEG, PNG, TIFF (multi-frame), XLSX, XLS, CSV | 2 | Done-verified | `services/document_processing/pipeline.py`, `pdf.py`, `images.py`, `spreadsheet.py`; `models/enums.py` | `test_pdf_processing.py`, `test_ocr_images.py`, `test_spreadsheet_parsing.py`, `test_processing_pipeline.py` | |
| DOC-03 | RULES | Validate extension, MIME, magic bytes; configurable max size | 2 | Done-verified | `services/document_processing/file_validation.py`; `MAX_UPLOAD_MB` | `test_file_validation.py` (33 cases) | |
| DOC-04 | RULES | Sanitize filenames; server-generated storage paths; SHA-256 on upload | 2 | Done-verified | `services/document_processing/file_validation.py`, `repositories/documents.py` | `test_file_validation.py`, `test_duplicate_upload_is_linked` | |
| DOC-05 | PDF T1 | Extract text from digital PDFs | 2 | Done-verified | `services/document_processing/pdf.py` | `test_digital_pages_are_not_ocred`, `test_hybrid_pdf_pages_persisted_and_searchable` | |
| DOC-06 | PDF T1, RULES | Multi-page PDFs page by page with bounded memory (~1,000 pages, batch size) | 2 → 5 | Done-verified | `services/document_processing/pdf.py` (reopen per `PDF_BATCH_SIZE`, `store_shrink`), `service.py` (batched commits), `scripts/benchmark_large_pdf.py` | `test_batches_cover_every_page_once`, `test_page_limit`; 1,000-page benchmark: 656.7 s, peak RSS 1,532 MB, 0 failed pages | Invoice stage loads all page text at once (small); memory measured at 40 and 1,000 pages only |
| DOC-07 | RULES | Per-page digital vs OCR heuristic; hybrid PDFs; don't OCR pages with usable text | 2 | Done-verified | `services/document_processing/pdf.py` (`choose_method`), ADR-020 | `test_choose_method_heuristic` (6), `test_hybrid_pdf_ocrs_only_scanned_pages`, e2e hybrid test | Thresholds not tuned on labelled data |
| DOC-08 | PDF T1 | OCR for scanned documents and images | 2 | Done-verified | `services/document_processing/rapidocr_engine.py`, `images.py`, `pdf.py` | `test_ocr_images.py` (real RapidOCR), e2e hybrid PDF | |
| DOC-09 | PDF T1, RULES | Poor image quality: grayscale, deskew, denoise, contrast, upscale | 2 | Done-verified | `services/document_processing/preprocess.py`, ADR-021 | `test_estimate_skew_recovers_rotation` (5), `test_rapidocr_on_skewed_noisy_jpeg`, `test_low_resolution_input_is_upscaled` | Deskew range ±10° |
| DOC-10 | RULES | Record OCR confidence per page | 2 | Done-verified | `services/document_processing/pdf.py`, `images.py`, `repositories/documents.py` | `test_rapidocr_reads_clean_invoice_text`, e2e hybrid PDF (stored value checked) | Mean of line confidences |
| DOC-11 | PDF T1, RULES | Parse spreadsheets: all sheets, keep sheet name and row numbers | 2 | Done-verified | `services/document_processing/spreadsheet.py`, ADR-022 | `test_xlsx_all_sheets_with_row_numbers`, `test_xls_parsed_with_dates`, `test_workbook_pages_and_mapped_invoices_persisted` | |
| DOC-12 | RULES | CSV encoding and delimiter detection | 2 | Done-verified | `services/document_processing/spreadsheet.py` | `test_csv_encoding_and_delimiter_detection` (4), `test_detect_delimiter_fallback` | |
| DOC-13 | PDF T1, RULES | Corrupt / password-protected / unsupported files fail with a specific code, never a crash | 2 | Done-verified | `services/document_processing/errors.py` and all readers; `documents.error_code` | corrupt PDF/XLSX/XLS/JPEG, encrypted PDF and XLSX, unsupported/mismatched types (unit); `test_corrupt_file_records_error_code` (e2e) | Encrypted `.xls` relies on xlrd's message; no real encrypted `.xls` fixture |
| DOC-14 | RULES | Per-page metadata: page no., method, char count, OCR confidence, duration, errors | 2 | Done-verified | `services/document_processing/types.py`, `service.py`, `repositories/documents.py` | `test_hybrid_pdf_pages_persisted_and_searchable`, `test_page_level_ocr_failure_does_not_stop_document` | |

## AI extraction (EXT)

| Requirement ID | Source | Requirement | Implementation Phase | Status | Source Files | Tests | Known Limitations |
|---|---|---|---|---|---|---|---|
| EXT-01 | PDF T2 | Extract invoice no., date, supplier, customer, subtotal, tax, total, currency, line items | 2 | Done-verified | `services/extraction/extractor.py`, `column_mapping.py`, `repositories/invoices.py` | `test_multi_invoice_hybrid_pdf_end_to_end` (real Groq), `test_extractor.py`, `test_column_mapping.py`; evaluation: field accuracy 0.9975, line items F1 1.0 on 51 invoices | Synthetic layouts only |
| EXT-02 | PDF T2, RULES | Structured JSON validated with Pydantic | 2 | Done-verified | `services/extraction/schemas.py` (`LlmInvoice`, `INVOICE_JSON_SCHEMA`) | `test_schema_and_pydantic_model_agree`, real-Groq e2e | |
| EXT-03 | PDF T2, RULES | Missing or uncertain values are null, never invented | 2 | Done-verified | `services/extraction/grounding.py`, `extractor.py`, ADR-024 | `test_invented_values_are_removed_by_grounding`, `test_missing_values_stay_null_and_flag_review`, `test_ambiguous_date_not_guessed` | Grounding checks presence, not position |
| EXT-04 | RULES | Groq SDK behind `LLMProvider`; model, timeout, retries from env | 2 | Done-verified | `services/extraction/llm.py`, `core/config.py` | `test_llm_provider.py` (20), real-Groq e2e | |
| EXT-05 | RULES | Verify `openai/gpt-oss-120b` availability and strict `json_schema` support | 1→2 | Done-verified | `scripts/verify_groq.py` | script output (`test_results.md`); real-Groq e2e | Free-tier status not confirmable via API |
| EXT-06 | RULES | Deterministic invoice boundary detection before the LLM; LLM only for ambiguous groups | 2 | Done-verified | `services/extraction/boundaries.py`, ADR-023 | `test_boundaries.py` (18), real-Groq e2e | Rules tuned on synthetic layouts |
| EXT-07 | RULES | Multi-invoice documents; invoices spanning pages | 2 | Done-verified | `services/extraction/boundaries.py`, `service.py` | `test_invoice_spanning_pages_with_page_markers`, real-Groq e2e ([1,2],[3]) | |
| EXT-08 | RULES | One invoice-level unit per LLM call, never a whole document | 2 | Done-verified | `services/extraction/extractor.py`, `service.py` | `test_llm_fallback_resolves_only_ambiguous_group` (page 3 never sent), e2e request count | |
| EXT-09 | RULES | Source evidence (page + snippet) per field | 2 | Done-verified | `services/extraction/extractor.py`, `grounding.py`, `column_mapping.py`; `invoices.field_evidence` | `test_happy_path_normalises_types`, `test_workbook_pages_and_mapped_invoices_persisted` | Snippets not found on the cited page are dropped |
| EXT-10 | RULES | Spreadsheets: header-synonym column mapping first, LLM only if mapping fails | 2 | Done-verified | `services/extraction/column_mapping.py`, `service.py`, ADR-025 | `test_column_mapping.py` (9), e2e workbook test | LLM fallback treats an unmapped sheet as one invoice |
| EXT-11 | RULES | Bounded retries, backoff + jitter, 429 retry-after, timeouts, one JSON repair retry | 2 | Done-verified | `services/extraction/llm.py`, `extractor.py`, ADR-014 | `test_llm_provider.py`, `test_one_repair_retry_on_malformed_json`; evaluation run: 10 real 429s, all recovered | Token-window state is per job and per process, so concurrent jobs still hit 429s |
| EXT-12 | RULES | Track tokens and request counts per job | 2–3 | Done-verified | `services/pipeline.py` (`_record_usage`), `processing_jobs.llm_*`, `GET /stats` | `test_pdf_with_llm_completes_and_records_usage`; live run (1 request, 1,201 in / 751 out) |  |
| EXT-13 | RULES | Cache by hash(input + prompt version + model) | 2 | Done-verified | `services/extraction/cache.py` (Valkey) | `test_cache_hit_skips_provider`, `test_only_validated_output_is_cached`, real-Groq e2e (0 requests on re-run) | |
| EXT-14 | RULES | Prompt-injection defense (delimited data, untrusted-data system prompt, schema output) + tests | 2 | Done-verified | `prompts/invoice_extraction.py`, `services/extraction/grounding.py`, ADR-026 | `test_document_cannot_break_out_of_data_block`, `test_injected_values_not_in_source_are_dropped`, `test_prompt_injection_in_document_is_ignored` (real Groq) | Grounding cannot catch values printed by the injection itself |

## Validation (VAL)

| Requirement ID | Source | Requirement | Implementation Phase | Status | Source Files | Tests | Known Limitations |
|---|---|---|---|---|---|---|---|
| VAL-01 | PDF T3 | Missing required fields | 3 | Done-verified | `services/validation/rules.py`, ADR-029 | `test_missing_required_field_is_error` (4), `test_missing_optional_field_is_warning` (3) |  |
| VAL-02 | PDF T3 | Incorrect numeric values | 3 | Done-verified | `services/validation/rules.py`; raw printed values kept by `extractor.py`, `column_mapping.py` | `test_unparseable_amount_is_invalid_numeric`, `test_negative_amounts_warn`, `test_tax_exceeding_subtotal_warns` |  |
| VAL-03 | RULES | Invalid / ambiguous dates | 3 | Done-verified | `services/validation/rules.py` | `test_unparseable_date_is_invalid_date`, `test_ambiguous_date_is_error`, `test_future_and_implausible_dates_are_warnings` |  |
| VAL-04 | PDF T3 | Line items: qty x unit price = amount; sum of lines vs subtotal | 3 | Done-verified | `services/validation/rules.py` | `test_line_amount_mismatch_and_tolerance`, `test_subtotal_mismatch`, `test_line_amount_missing_warns` |  |
| VAL-05 | PDF T3 | Subtotal + tax vs total | 3 | Done-verified | `services/validation/rules.py` | `test_total_mismatch_*` (2), `test_missing_subtotal_falls_back_to_line_sum_for_total`; live run (`TOTAL_MISMATCH` on 221.00) |  |
| VAL-06 | RULES | Currency inconsistency | 3 | Done-verified | `services/validation/rules.py`, `currencies.py` | `test_currency_inconsistent_in_document`, `test_unknown_currency_code` | Compared within one document |
| VAL-07 | PDF T3, RULES | Duplicate invoices (normalized supplier + number + total) | 3 | Done-verified | `repositories/invoices.py` (`duplicate_key`), `services/validation/service.py`, ADR-030; `DUPLICATE_KEY_FIELDS` | `test_duplicate_invoice_across_documents`, `test_duplicate_is_error_and_names_key_fields` | Exact key match; fuzzy matching is cross-verification (Phase 4) |
| VAL-08 | PDF T3, RULES | Flag records for manual review (any error-severity result) | 3 | Done-verified | `rules.py` (`requires_review`), `validation/service.py`, `pipeline.py` | `test_validation_errors_mark_review_and_correction_revalidates`, `test_extraction_review_reasons_force_review` |  |
| VAL-09 | RULES | Result fields: rule code, severity, field, expected vs actual, message | 3 | Done-verified | `rules.py` (`ValidationResult`), `models/invoice.py`, `GET …/validation-errors` | `test_validation_errors_mark_review_and_correction_revalidates` (expected 110, actual 111) | Line number is in the message; no separate column |
| VAL-10 | RULES | Pure Python, Decimal only, no LLM; tolerance configurable | 3 | Done-verified | `services/validation/rules.py`; `VALIDATION_ROUNDING_TOLERANCE` | `test_total_mismatch_uses_decimal_not_float`, `test_line_amount_mismatch_and_tolerance` |  |

## Cross-verification (VER)

| Requirement ID | Source | Requirement | Implementation Phase | Status | Source Files | Tests | Known Limitations |
|---|---|---|---|---|---|---|---|
| VER-01 | PDF Scenario, RULES | PDF-to-PDF: duplicates, matches, missing in A/B, field discrepancies | 4 | Done-verified | `services/verification/` (`matching.py`, `service.py`) | `test_pdf_to_pdf_verification`; matching unit tests |  |
| VER-02 | PDF Scenario, RULES | PDF-to-Excel/CSV weighted match score (0.5 / 0.2 / 0.1 / 0.2), configurable | 4 | Done-verified | `services/verification/matching.py`, `core/config.py` (`VERIFY_*`) | `test_score_components_and_weights`, `test_pdf_to_spreadsheet_verification`; live run | Greedy one-to-one assignment (ADR-035) |
| VER-03 | RULES | Auto-match threshold and review band | 4 | Done-verified | `matching.py` (`match`) | `test_amount_difference_needs_review_with_discrepancy`, `test_threshold_reached_despite_float_weights` |  |
| VER-04 | RULES | Output: matched, unmatched per side, duplicates, discrepancies, source refs, review flags | 4 | Done-verified | `service.py` (`_ref`, summary), `api/routes/verifications.py` | `test_pdf_to_spreadsheet_verification`, `test_duplicates_within_a_side_are_reported_and_not_matched`; live run | Refs are snapshots (ADR-036) |

## Backend API and workers (API)

| Requirement ID | Source | Requirement | Implementation Phase | Status | Source Files | Tests | Known Limitations |
|---|---|---|---|---|---|---|---|
| API-01 | PDF T4 | Upload endpoint (multiple files) | 3 | Done-verified | `api/routes/documents.py`, `main.py` (size guard) | upload tests in `test_api_jobs.py` (5); live run |  |
| API-02 | PDF T4 | Processing status / progress endpoint | 3 | Done-verified | `GET /api/v1/documents/{id}/status`, `services/pipeline.py` | `test_csv_upload_process_and_read_everything`; live run polled to 100% | Polling only; no SSE |
| API-03 | PDF T4 | Extracted results endpoints (detail, invoices, validation errors) | 3 | Done-verified | `api/routes/documents.py`, `invoices.py` | `test_csv_upload_process_and_read_everything`, `test_validation_errors_mark_review_and_correction_revalidates` |  |
| API-04 | PDF T4 | Document search endpoints (keyword, semantic) | 4 | Done-verified | `api/routes/search.py` | `test_full_text_search_with_highlights`, `test_invoice_filters`, `test_semantic_search_*`; live run |  |
| API-05 | PDF T4 | Manual correction endpoint with history and revalidation | 3 | Done-verified | `api/routes/invoices.py`, `services/corrections.py`, ADR-031 | `test_validation_errors_mark_review_and_correction_revalidates`, `test_line_item_correction_add_and_delete` |  |
| API-06 | PDF T4 | Reprocess failed jobs | 3 | Done-verified | `POST …/reprocess`, ADR-032 | `test_reprocess_rules`, `test_reprocess_with_corrections_needs_force`, `test_corrupt_pdf_fails_with_code` |  |
| API-07 | RULES | List with filters + pagination; processing history; dashboard stats; verify endpoint | 3–4 | Done-verified | `api/routes/documents.py`, `jobs.py` (`/history`), `verifications.py`, `repositories/documents.py` | `test_list_filters_and_pagination`, `test_global_history`, `test_verification_errors`, stats checks |  |
| API-08 | PDF T4 | Background processing for OCR and AI | 3 | Done-verified | `workers/tasks.py` (`documents.process`), `services/pipeline.py` | live run through the Compose worker; `test_api_jobs.py` (pipeline in-process) |  |
| API-09 | RULES | Celery states queued/processing/completed/requires_review/failed; progress in DB | 3 | Done-verified | `services/jobs.py`, `pipeline.py`, ADR-027 | `test_csv_upload_process_and_read_everything`, `test_transient_*`, `test_corrupt_pdf_fails_with_code`; live run |  |
| API-10 | RULES | Idempotent tasks, bounded retries, stuck-job recovery, duplicate-processing prevention | 3 | Done-verified | `services/jobs.py`, `pipeline.py`, `workers/celery_app.py` (beat), ADR-027/028 | `test_enqueue_is_idempotent_and_claim_is_exclusive`, `test_stuck_job_recovery`, `test_broker_outage_leaves_job_queued`, `test_transient_*` (2); worker log shows startup sweep | A real worker kill was not exercised |
| API-11 | RULES | OpenAPI / Swagger enabled | 1 | Done-verified | `main.py` | `test_openapi_lists_health_routes`; `/docs` 200 | |
| API-12 | RULES | Consistent error response schema | 1 | Done-verified | `core/errors.py`, `schemas/errors.py` | `test_not_found_uses_error_schema`, `test_unhandled_error_is_generic` | |
| API-13 | Phase 1 | `GET /health` liveness | 1 | Done-verified | `api/routes/health.py` | `test_health_ok_with_security_headers`; curl 200 | |
| API-14 | Phase 1 | Readiness with real DB, pgvector, queue and storage checks | 1 | Done-verified | `services/health.py` | `test_readiness_with_real_dependencies`, `test_ready_reports_503_*`; curl 200 | |
| API-15 | RULES | Thin routers, services, repositories (layering) | 1+ | Done-verified | `backend/app/{api,services,repositories}` | API e2e tests exercise every layer | Reviewed by hand; no import-linter |
| API-16 | RULES | Structured JSON logging | 1 | Done-verified | `core/logging.py` | worker and API logs observed as JSON (`test_results.md`) | |

## Database and search (DB, SRC)

| Requirement ID | Source | Requirement | Implementation Phase | Status | Source Files | Tests | Known Limitations |
|---|---|---|---|---|---|---|---|
| DB-01 | PDF T5, RULES | Store document metadata, extracted text, structured results, validation errors, processing history (11 tables) | 1 | Done-verified | `models/*.py`, `migrations/versions/0001_initial_schema.py` | `test_required_tables_exist`, `test_upgrade_matches_models_and_constraints_hold` | |
| DB-02 | RULES | PKs, FKs, constraints, indexes, timestamps; NUMERIC for money | 1 | Done-verified | same | parity test + CHECK rejection tests | |
| DB-03 | RULES | Alembic only, no `create_all()` | 1 | Done-verified | `migrations/` | `test_database_is_at_migration_head`, `test_downgrade_and_reupgrade` | |
| DB-04 | Phase 1 | Schema documented with Mermaid ER diagram | 1 | Done-verified | `docs/database_schema.md` | Mermaid CLI render (`test_results.md`) | |
| SRC-01 | PDF T5, RULES | Keyword filtering: invoice no., supplier, customer, doc name, date range, status, currency | 4 | Done-verified | `repositories/search.py` (`search_invoices`) | `test_invoice_filters`; live run |  |
| SRC-02 | RULES | Postgres full-text (tsvector + GIN) over extracted text | 4 | Done-verified | `repositories/search.py` (`search_text`), `document_pages.text_search` | `test_full_text_search_with_highlights`, `test_full_text_query_syntax_is_safe` | Highlights as segments (ADR-041) |
| SRC-03 | PDF T5, RULES | Semantic search: chunk with overlap, local embeddings, pgvector, refs + scores | 4 | Done-verified | `services/search/` (`chunking.py`, `service.py`), pipeline `_index` stage | `test_pipeline_indexes_pages`, `test_reprocess_replaces_chunks`, chunking unit tests; live run |  |
| SRC-04 | RULES | `VectorStore` interface, pgvector the only implementation | 4 | Done-verified | `services/search/vector_store.py` (`VectorStore`, `PgVectorStore`) | `test_semantic_search_with_injected_embedder`, `test_real_embedding_model_finds_meaning_not_words` |  |
| SRC-05 | RULES | Local embeddings `all-MiniLM-L6-v2` | 4 | Done-verified | `services/search/embedder.py`, `model_cache` volume, startup warm-up | `test_real_embedding_model_finds_meaning_not_words`; live run | CPU only |

## Frontend (UI)

| Requirement ID | Source | Requirement | Implementation Phase | Status | Source Files | Tests | Known Limitations |
|---|---|---|---|---|---|---|---|
| UI-01 | PDF T6, RULES | Next.js App Router, TypeScript, Tailwind, shadcn/ui, Lucide | 1 | Done-verified | `frontend/` | lint, typecheck, build | |
| UI-02 | RULES | 9 pages: Dashboard, Documents, Upload, Queue, Details, Review, Cross-Verification, Search, History | 1 → 2–4 | Done-verified | `frontend/src/app/**/page.tsx`, `frontend/src/components/views/`, `components/shell/` | lint, typecheck, build; `scripts/ui_interaction_check.js` (redesign, 2026-12-17: 25/25 passed, 0 console errors, 0 failed requests): every sidebar item opens its page |  |
| UI-03 | PDF T6 | Upload multiple documents (drag and drop) | 2 | Done-verified | `frontend/src/components/views/upload.tsx` | `tests/upload.test.tsx` (file picker, several files, rejection reasons); headless Chromium check of the live stack (wrap-up, `test_results.md`): 2 files dropped, 2 picked, both batches accepted and processed | Drag and drop is covered by the browser run only, not by a unit test |
| UI-04 | PDF T6 | Monitor progress (real backend progress) | 2 | Done-verified | `frontend/src/components/views/upload.tsx`, `queue.tsx`, `document-detail.tsx`, `hooks/use-api.ts` | `tests/upload.test.tsx` (polled status to completion) | Polling, not push (ADR-043) |
| UI-05 | PDF T6 | Inspect extracted information; original document preview | 3 | Done-verified | `frontend/src/components/views/document-detail.tsx`, `components/document-viewer.tsx`, `review.tsx` | `scripts/ui_interaction_check.js` (redesign, 2026-12-17: 25/25 passed, 0 console errors, 0 failed requests): tabs, viewer page and zoom controls, source-page jump, review Show original | Viewer uses the browser's PDF viewer; only the frame URL was checked headless, not the rendered pages; Full screen not tested |
| UI-06 | PDF T6 | Review validation errors | 3 | Done-verified | `frontend/src/components/views/review.tsx`, `document-detail.tsx` (`FindingsTable`) | `tests/correction.test.tsx` checks the state after revalidation; `scripts/ui_interaction_check.js` (redesign, 2026-12-17: 25/25 passed, 0 console errors, 0 failed requests): edit, cancel, save and revalidate |  |
| UI-07 | PDF T6 | Correct values (fields and line items) + revalidation | 3 | Done-verified | `frontend/src/components/views/review.tsx`, `src/lib/correction.ts` | `tests/correction.test.tsx` (changed fields only, line add/delete, inline errors, version conflict) |  |
| UI-08 | PDF T6 | Search processed documents (keyword + semantic) | 4 | Done-verified | `frontend/src/components/views/search.tsx` | `tests/search.test.tsx` (keyword, invoice filters, semantic, disabled) |  |
| UI-09 | RULES | Verification results; reprocess; filtering and pagination | 4 | Done-verified | `frontend/src/components/views/verification.tsx`, `document-detail.tsx` (reprocess), list views | `scripts/ui_interaction_check.js` (redesign, 2026-12-17: 25/25 passed, 0 console errors, 0 failed requests): verification run from the form (2 matched, 1 review, 1 + 1 unmatched), field comparison, filters on Documents, Queue, History and Search | Pagination past one page and reprocess not exercised in the redesign run; see `frontend-interaction-audit.md` |
| UI-10 | RULES | API types generated from OpenAPI, no hand-written duplicates | 1 | Done-verified | `scripts/export_openapi.py`, `src/lib/api/schema.d.ts`, `package.json` (`gen:api`, `check:api`) | `npm run check:api` | |
| UI-11 | RULES | `NEXT_PUBLIC_API_URL` as build arg; browser vs container URL documented | 1 | Done-verified | `frontend/Dockerfile`, `docker-compose.yml`, README | Image built with the build arg; `scripts/ui_interaction_check.js` (redesign, 2026-12-17: 25/25 passed, 0 console errors, 0 failed requests) |  |
| UI-12 | RULES | Enterprise style; no fake data; honest loading/empty/error states | 1 → 2–4 | Done-verified | `globals.css` (tokens), `components/ui/`, `components/shell/`, `app/layout.tsx` | `scripts/ui_interaction_check.js` (redesign, 2026-12-17: 25/25 passed, 0 console errors, 0 failed requests): no page-level sideways scroll at 1920, 1440, 1280, 1024, 768 and 390 px; KPIs equal `/stats`; token-only colours (grep, 0 matches) | No screen-reader, keyboard-only or cross-browser testing; some required palette pairs are just under WCAG AA (ADR-050) |
| UI-13 | RULES | Use `reference/*.html` if present | 1 | Done-verified | n/a | Folder absent (checked) | No reference provided; CLAUDE.md style used |
| UI-14 | Redesign brief | Cottage redesign: navy/orange tokens, collapsible shell, breadcrumbs, notifications, toasts; every visible control works or is marked unsupported | Redesign | Done-verified | `frontend/src/components/shell/`, `components/ui/`, `docs/frontend-interaction-audit.md`, ADR-050 to ADR-054 | `scripts/ui_interaction_check.js` (redesign, 2026-12-17: 25/25 passed, 0 console errors, 0 failed requests); lint, typecheck, build; 15 unit tests | Unsupported by the API and left out: delete, job cancel, sorting, date filters, sign-in; notifications derived from history |
| UI-15 | Refinement brief | Compact overview (6 KPIs, status donut, extraction-method columns), 64 px icon-rail sidebar, first-load screen, route and page skeletons, busy buttons, real processing stages | Refinement | Done-verified | `frontend/src/components/ui/charts.tsx`, `ui/skeletons.tsx`, `ui/processing.tsx`, `shell/sidebar.tsx`, `shell/app-loader.tsx`, `app/*/loading.tsx`, ADR-055 to ADR-058 | `scripts/ui_refinement_check.js` (2026-12-17: 40/40 passed; only the 503 and aborted script chunks it forced itself); `scripts/ui_interaction_check.js` rerun 25/25, 0 console errors, 0 failed requests; lint, typecheck, build; 16 unit tests | No time-series endpoint, so no date range or trend charts; findings rows cannot filter Review by rule; chart tooltips are pointer-only (numbers also shown as text); target screenshots referenced in the brief were not provided |

## Security (SEC)

| Requirement ID | Source | Requirement | Implementation Phase | Status | Source Files | Tests | Known Limitations |
|---|---|---|---|---|---|---|---|
| SEC-01 | PDF, RULES | Env-based secrets, no hardcoded keys, `.env` gitignored | 1 | Done-verified | `core/config.py`, `.env.example`, `.gitignore` | `test_groq_key_is_never_rendered`; `git check-ignore .env` | |
| SEC-02 | RULES | CORS restricted via env | 1 | Done-verified | `main.py`, `core/config.py` | `test_cors_allows_only_configured_origin`, `test_wildcard_cors_rejected` | |
| SEC-03 | RULES | Safe error messages (no traces or paths to clients) | 1 | Done-verified | `core/errors.py` | `test_unhandled_error_is_generic` | |
| SEC-04 | RULES | Non-root containers, service isolation, internal DB/queue | 1 | Done-verified | Dockerfiles, compose `data` network `internal: true` | `id` in containers; `ps` shows no published db/valkey ports | |
| SEC-05 | RULES | Parameterized DB access | 1+ | Done-verified | SQLAlchemy expressions everywhere; LIKE input escaped (`_escape_like`) | `test_list_filters_and_pagination` (`%` is literal) | Two DDL statements in test fixtures use generated names, not user input |
| SEC-06 | RULES | No sensitive data in logs (path only, no query strings or bodies) | 1 | Done-verified | `main.py` request log, `SecretStr` key | `test_logs_hold_no_query_body_headers_or_key` (marker in query, body, headers and key never reaches a formatted log line or the settings repr) | Covers the app's own loggers; third-party libraries at DEBUG level are not audited |
| SEC-07 | RULES | Groq key redacted everywhere; print only `x-ratelimit-*` headers | 1+ | Done-verified | `SecretStr`, `scripts/verify_groq.py`, `llm.py` | `test_groq_key_is_never_rendered`, `test_key_not_in_repr_or_errors`; script output | |
| SEC-08 | RULES | Upload validation (see DOC-03, DOC-04) | 2–3 | Done-verified | `file_validation.py`, upload route, size guard | `test_file_validation.py`, upload tests in `test_api_jobs.py` |  |
| SEC-09 | RULES | Prompt-injection defense (see EXT-14) | 2 | Done-verified | see EXT-14 | see EXT-14 | |
| SEC-10 | RULES | Synthetic data only in repo and to external APIs | all | Done-verified | `.gitignore` (`real_documents/`, `storage/*`) | `git status` checks before commits | |
| SEC-11 | RULES | Security headers on API and frontend | 1 | Done-verified | `main.py`, `next.config.ts` | `test_health_ok_with_security_headers`; curl headers | |
| SEC-12 | RULES | Auth, RBAC, multi-tenancy excluded | n/a | Not done | | | Known limitation, by rule |

## Testing and evaluation (TST, PERF)

| Requirement ID | Source | Requirement | Implementation Phase | Status | Source Files | Tests | Known Limitations |
|---|---|---|---|---|---|---|---|
| TST-01 | RULES | pytest with `unit` and `e2e` markers matching folders; real Postgres, never SQLite | 1 | Done-verified | `pytest.ini`, `tests/`, `scripts/tests/` | `pytest -m unit` 240 passed; `-m e2e` 53 passed; `scripts/tests` 15 passed |  |
| TST-02 | PDF T7 | Tests: document processing | 2 | Done-verified | `tests/unit/test_file_validation.py`, `test_pdf_processing.py`, `tests/e2e/test_processing_pipeline.py` | 51 passed | |
| TST-03 | PDF T7 | Tests: OCR | 2 | Done-verified | `tests/unit/test_ocr_images.py` | 12 passed (real RapidOCR) | |
| TST-04 | PDF T7 | Tests: spreadsheet parsing | 2 | Done-verified | `tests/unit/test_spreadsheet_parsing.py`, `test_column_mapping.py` | 27 passed | |
| TST-05 | PDF T7 | Tests: AI extraction (incl. prompt injection) | 2 | Done-verified | `tests/unit/test_extractor.py`, `test_llm_provider.py`, `test_boundaries.py`, `test_normalize.py`; `tests/e2e/test_groq_extraction.py` | 85 passed (2 against real Groq) | |
| TST-06 | PDF T7 | Tests: validation | 3 | Done-verified | `tests/unit/test_validation_rules.py`, `tests/e2e/test_api_jobs.py` | 26 unit + e2e validation, duplicate and correction tests |  |
| TST-07 | PDF T7 | Tests: API endpoints | 1 → 3 | Done-verified | `tests/unit/test_app.py`, `tests/e2e/test_api_jobs.py`, `test_search_verification.py`, `test_services.py` | 293 backend tests passed |  |
| TST-08 | PDF T7 | Tests: failure scenarios | 1 → 3 | Done-verified | readiness 503, generic 500, CHECK rejections; corrupt/encrypted/oversized files; OCR page failure; LLM timeouts, 429, bad output; API 404/409/411/413/422; stuck jobs; broker and DB outages | 249 passed |  |
| TST-09 | RULES | Frontend tests for upload, correction and search flows | 2–4 | Done-verified | `frontend/tests/` (upload, correction, search) | 21 tests passed (Node 25.2.0 host, 2026-12-17, after the audit fixes) |  |
| TST-10 | RULES | Seeded synthetic dataset with ground truth (layouts, scanned, errors, duplicates, multi-invoice, mismatches) | 5 | Done-verified | `scripts/generate_dataset.py`, `scripts/evallib/synth.py`, ADR-046 | `test_generator_is_deterministic_and_complete`, `test_injected_defects_produce_expected_findings` | Three synthetic layouts; cleaner than real invoices |
| PERF-01 | PDF T7 | Measured extraction accuracy (field-level, line-item P/R/F1) | 5 | Done-verified | `scripts/evaluate.py`, `scripts/evallib/metrics.py`, `docs/evaluation_report.md` | Evaluation run: fields 0.9975 (407/408), line items P/R/F1 1.0 (148/148) | 51 synthetic invoices, one run |
| PERF-02 | PDF T7 | Processing time; average time per page | 5 | Done-verified | `docs/evaluation_report.md`, `docs/evaluation/results.json`, `benchmark_1000.json` | Labelled run: 19.9 s/page (mostly LLM and rate-limit wait); benchmark without LLM: 0.657 s/page | Machine- and quota-dependent |
| PERF-03 | PDF T7 | Document success rate and failure rate | 5 | Done-verified | `docs/evaluation_report.md` | Success 0.963 (26/27), failure 0.037 (the password-protected file, as intended) | Damaged PDF ran before its review-reason fix |
| PERF-04 | RULES | Validation P/R; cross-verification accuracy; LLM usage stats | 5 | Done-verified | `docs/evaluation_report.md` | Validation P 0.778, R 1.0; verification 19/19, discrepancy recall 4/4; 51 requests, 50,758 / 39,409 tokens, 10 x 429 | All 4 validation FPs come from the damaged file's partial invoice |
| PERF-05 | RULES | ~1,000-page benchmark: time and peak memory (non-LLM); measured LLM throughput | 5 | Done-verified | `scripts/benchmark_large_pdf.py`, ADR-048 | 1,000 pages in 656.7 s, peak RSS 1,532 MB, boundaries P 0.989 R 0.9945; Groq 4.63 units/min on 15 units, 0 x 429 | In-process, not via HTTP/Celery; LLM on 15 of 725 units only, not extrapolated |
| PERF-06 | PDF | Smooth performance, speed, scalability, reliability | all | Partial | ADR-048, `pipeline.py`, `workers/` | 1,000-page benchmark (bounded memory, 1,532 MB peak); evaluation 26/27 as expected, 10 x 429 all recovered; recovery and retry tests | Single host, 2 worker processes; scaling out not tested; OCR about 4.9 s per scanned page; Groq free tier caps extraction at about 3 to 4 invoices per minute |

## Deliverables (DEL)

| Requirement ID | Source | Requirement | Implementation Phase | Status | Source Files | Tests | Known Limitations |
|---|---|---|---|---|---|---|---|
| DEL-01 | PDF D1 | Git repository with source code | 1+ | Partial | local repo, conventional commits | `git log`; history scanned for keys (none) | Local only; never pushed (by rule). The owner pushes it |
| DEL-02 | PDF D2 | README and setup instructions | 1+ | Done-verified | `README.md` | Wrap-up: frontend commands in a fresh clone; health, ready, migrate, API demo, all test commands, dataset generation and a 40-page benchmark on the live stack | Full evaluation and 1,000-page benchmark commands ran in Phase 5, not again; no run on a clean machine |
| DEL-03 | PDF D3 | Architecture diagram and database schema | 1 | Done-verified | `docs/architecture.md`, `docs/database_schema.md` | Mermaid CLI renders all 6 diagrams | |
| DEL-04 | PDF D4 | Working backend API and frontend | 1 → 4 | Done-verified | `backend/`, `frontend/` | 356 backend + 21 frontend tests; live runs through the stack; `scripts/ui_interaction_check.js` (after the audit fixes, 2026-12-17: 25/25 passed, 0 console errors, 0 failed requests) |  |
| DEL-05 | PDF D5 | PDF, image, Excel and CSV pipelines | 2–3 | Done-verified | `services/document_processing/`, `services/extraction/`, `services/pipeline.py` | Phase 2 service tests per format; job pipeline e2e for CSV and PDF; live run | Images and XLSX run through the same job code but have no separate job-level test |
| DEL-06 | PDF D6 | Automated tests and test results | 1+ | Done-verified | `backend/tests`, `scripts/tests`, `frontend/tests`, `docs/test_results.md` | 356 + 15 + 21 passed (2026-12-17, after the audit fixes) |  |
| DEL-07 | PDF D7 | Evaluation report with measured metrics | 5 | Done-verified | `docs/evaluation_report.md`, `docs/evaluation/*.json` | Evaluation and benchmark runs on 2026-12-14 | Synthetic data only |
| DEL-08 | PDF D8 | Recorded walkthrough | 5 | Not done | `docs/demo_script.md` | | Human task; no video exists |
| DEL-09 | PDF D9 | AI prompts and AI-assistance disclosure | 1+ | Partial | `docs/ai_prompts.md`, `docs/ai_disclosure.md` | | Human verification pending |

## Rules-file process requirements (RULES)

| Requirement ID | Source | Requirement | Implementation Phase | Status | Source Files | Tests | Known Limitations |
|---|---|---|---|---|---|---|---|
| DEL-10 | RULES | Docker Compose stack with health checks; backend and worker share one image; model weights cached in a volume; CPU-only torch | 1 | Done-verified | `docker-compose.yml`, `backend/Dockerfile` | `compose ps` all healthy; `torch 2.15.0+cpu`; cached second embedding load | |
| DEL-11 | RULES | Runs on macOS Apple Silicon and Linux | 1 | Partial | env report | macOS arm64 + Linux arm64 verified; amd64 backend image builds and 240 unit tests pass under emulation | Full stack not run on an amd64 host |
| DEL-12 | RULES | Versions pinned after verifying compatibility; only the selected OCR engine in requirements | 1 | Done-verified | `requirements.in/.txt` | env report §2–3 | |
| DEL-13 | RULES | Decisions recorded with alternatives, trade-offs, verification | 1+ | Done-verified | `docs/decisions.md` | n/a (document) | |
| DEL-14 | RULES | Docs set (architecture, schema, API, evaluation, test results, prompts, disclosure, demo, decisions, environment, traceability) | 1 → 5 | Done-unverified | `docs/` | | AI disclosure: human verification pending; no walkthrough video exists |
| DEL-15 | RULES | Final audit table with statuses | 5 | Done-verified | `docs/final_audit.md` | Counts checked against this file by script | Human review of the audit pending |
