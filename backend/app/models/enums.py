"""Allowed values for status-like text columns (enforced by CHECK constraints)."""

FILE_TYPES = ("pdf", "jpg", "png", "tiff", "xlsx", "xls", "csv")
DOCUMENT_STATUSES = ("queued", "processing", "completed", "requires_review", "failed")
JOB_STATUSES = DOCUMENT_STATUSES
JOB_TYPES = ("process", "reprocess", "revalidate")
PAGE_METHODS = ("digital", "ocr", "spreadsheet")
SEVERITIES = ("error", "warning", "info")
VERIFICATION_KINDS = ("pdf_pdf", "pdf_spreadsheet")
VERIFICATION_RUN_STATUSES = ("queued", "processing", "completed", "failed")
VERIFICATION_OUTCOMES = (
    "matched",
    "needs_review",
    "unmatched_left",
    "unmatched_right",
    "duplicate_left",
    "duplicate_right",
)
