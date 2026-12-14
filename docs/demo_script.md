# Demo script and recording checklist

No recording exists yet. The project owner records the walkthrough after the final phase.

## Script

1. Start the stack: `docker compose up -d`, then `docker compose ps` with all services healthy.
2. Show `/ready` and Swagger at `/docs`.
3. Upload page: drag in a mixed batch (digital PDF, scanned PDF, image, XLSX, CSV) and one corrupt file. Show the rejection reason and the per-file progress bars.
4. Processing queue: stages and progress while the worker runs; LLM requests and tokens per job.
5. Document details: invoices with line items and validation findings, page methods and OCR confidence, page text, the original file, history.
6. Validation and review: pick an invoice that needs review, correct a value or a line item, save, and show revalidation and the correction history.
7. Cross-verification: a PDF against its spreadsheet ledger; walk through matched, needs-review and unmatched rows, the score breakdown, discrepancies and source refs.
8. Search: a keyword query with highlights, invoice filters (supplier, date range), and a semantic query that finds a page without sharing its words.
9. Dashboard and processing history.
10. Show the test run and the evaluation report numbers. *(Phase 5)*

## Recording checklist

- [ ] Fresh clone, `cp .env.example .env`, own Groq key set (never shown on screen)
- [ ] Synthetic data only; no real financial documents
- [ ] Terminal font readable; browser zoom 100–125%
- [ ] No secrets visible in terminal history, `.env` or the browser
- [ ] Under 10 minutes; show a failure case (corrupt file) as well as success
