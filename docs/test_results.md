# Test results

Raw output of commands run during Phases 1 and 2 on 2026-12-14 (macOS arm64 host, Docker Desktop Linux arm64 VM). Phase 2 comes first; the Phase 1 record follows unchanged. Output is pasted as captured; ANSI colour codes were stripped, and long outputs are trimmed where marked. Mocked (`unit`) and real-service (`e2e`) results are reported separately.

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
