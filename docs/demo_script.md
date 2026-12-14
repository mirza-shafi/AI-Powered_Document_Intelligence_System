# Demo script and recording checklist

No recording exists yet. The project owner records the walkthrough after the final phase.

## Script (structure; filled in once features exist)

1. Start the stack: `docker compose up -d`, then `docker compose ps` with all services healthy.
2. Show `/ready` and Swagger at `/docs`.
3. Upload a mixed batch (digital PDF, scanned PDF, image, XLSX, CSV). *(API available; UI upload page in Phase 4. Until then, use Swagger `/docs`)*
4. Watch progress in the processing queue. *(API: `/documents/{id}/status`, `/jobs`; UI page in Phase 4)*
5. Open a document: pages, extracted invoice, evidence, validation errors. *(API ready; UI in Phase 4)*
6. Correct a value and watch revalidation clear the error. *(API `PATCH /invoices/{id}` ready; UI in Phase 4)*
7. Run PDF-to-Excel cross-verification and walk through the discrepancies. *(Phase 4+)*
8. Keyword search and semantic search. *(Phase 4+)*
9. Show the test run and the evaluation report numbers. *(Phase 5)*

## Recording checklist

- [ ] Fresh clone, `cp .env.example .env`, own Groq key set (never shown on screen)
- [ ] Synthetic data only; no real financial documents
- [ ] Terminal font readable; browser zoom 100–125%
- [ ] No secrets visible in terminal history, `.env` or the browser
- [ ] Under 10 minutes; show a failure case (corrupt file) as well as success
