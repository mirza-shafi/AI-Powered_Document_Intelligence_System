# Evaluation report

**NOT RUN: the labelled dataset and the evaluation run are planned for a later phase.** Processing, extraction and validation exist (Phases 2 and 3) and pass their tests, but test assertions are not an evaluation: no labelled dataset has been generated and no metric below has been measured. No numbers in this file are placeholders. Every metric section stays empty until it has been run.

## Dataset

NOT RUN: dataset generator not built yet. Planned: a seeded generator in `scripts/` producing synthetic invoices with ground-truth JSON, covering several layouts, digital and scanned pages (noise, skew), missing fields, duplicates, arithmetic errors, multi-invoice and multi-page invoices, and mismatched PDF-vs-Excel records.

## Metrics and formulas

Formulas are fixed now so that later results can't be tuned to look better.

| Metric | Formula |
|---|---|
| Field accuracy (per field) | correct values / ground-truth invoices, after normalization (trimmed, case-folded text; ISO dates; Decimal amounts compared exactly; ISO 4217 currency). A `null` prediction for a non-null truth is wrong; a non-null prediction for a null truth is wrong. |
| Overall field accuracy | sum of correct field values / (invoices x 8 header fields) |
| Line-item precision / recall / F1 | A predicted line matches a true line when description (normalized) and amount match. P = matched / predicted, R = matched / true, F1 = 2PR / (P + R) |
| Processing time | wall time from job `started_at` to `finished_at` |
| Average time per page | total processing time / total pages |
| Document success rate | documents ending `completed` or `requires_review` / documents submitted |
| Document failure rate | documents ending `failed` / documents submitted |
| Validation precision / recall | against injected errors: P = flagged-and-injected / flagged, R = flagged-and-injected / injected |
| Cross-verification accuracy | correctly classified pairs (matched / unmatched / duplicate) / ground-truth pairs |
| LLM usage | requests, input and output tokens, retries and 429 count, summed from `processing_jobs` |

## Results

| Metric | Value |
|---|---|
| All metrics | NOT RUN: no labelled dataset yet |

## Large-document benchmark

NOT RUN: benchmark not built yet. Planned: a seeded ~1,000-page mixed digital/scanned PDF through the non-LLM pipeline, recording total time, time per page and peak memory. LLM extraction runs only on invoice units within free-tier limits, and the report gives measured throughput with no extrapolation.
