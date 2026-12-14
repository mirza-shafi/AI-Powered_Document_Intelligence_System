from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict

DocumentStatus = Literal["queued", "processing", "completed", "requires_review", "failed"]
FileType = Literal["pdf", "jpg", "png", "tiff", "xlsx", "xls", "csv"]


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class JobOut(ORM):
    id: uuid.UUID
    document_id: uuid.UUID
    job_type: str
    status: DocumentStatus
    stage: str | None
    progress_pct: int
    attempts: int
    max_attempts: int
    error_code: str | None
    error_message: str | None
    llm_requests: int
    llm_tokens_in: int
    llm_tokens_out: int
    llm_retries: int
    llm_429_count: int
    heartbeat_at: datetime | None
    started_at: datetime | None
    finished_at: datetime | None
    created_at: datetime
    updated_at: datetime


class JobListItem(JobOut):
    document_filename: str


class DocumentSummary(ORM):
    id: uuid.UUID
    original_filename: str
    file_type: FileType
    mime_type: str
    size_bytes: int
    sha256: str
    status: DocumentStatus
    page_count: int | None
    error_code: str | None
    error_message: str | None
    duplicate_of_document_id: uuid.UUID | None
    created_at: datetime
    updated_at: datetime


class PageSummary(ORM):
    page_number: int
    sheet_name: str | None
    method: Literal["digital", "ocr", "spreadsheet"]
    char_count: int
    ocr_confidence: float | None
    duration_ms: int | None
    error_code: str | None
    error_message: str | None


class PageText(PageSummary):
    text: str | None


class DocumentDetail(DocumentSummary):
    pages: list[PageSummary]
    latest_job: JobOut | None
    invoice_count: int
    invoices_requiring_review: int
    validation_error_count: int


class DocumentStatusOut(BaseModel):
    document_id: uuid.UUID
    status: DocumentStatus
    progress_pct: int
    stage: str | None
    job: JobOut | None


class UploadError(BaseModel):
    code: str
    message: str


class UploadItem(BaseModel):
    filename: str
    accepted: bool
    document_id: uuid.UUID | None = None
    job_id: uuid.UUID | None = None
    status: DocumentStatus | None = None
    duplicate_of_document_id: uuid.UUID | None = None
    error: UploadError | None = None


class UploadResponse(BaseModel):
    items: list[UploadItem]
    accepted: int
    rejected: int


class HistoryEvent(ORM):
    id: int
    job_id: uuid.UUID | None
    event: str
    stage: str | None
    from_status: str | None
    to_status: str | None
    message: str | None
    details: dict[str, Any] | None
    created_at: datetime


class HistoryListItem(HistoryEvent):
    document_id: uuid.UUID
    document_filename: str


class StatusCount(BaseModel):
    status: str
    count: int


class RuleCount(BaseModel):
    rule_code: str
    severity: str
    count: int


class DashboardStats(BaseModel):
    documents_total: int
    documents_by_status: list[StatusCount]
    pages_total: int
    pages_by_method: list[StatusCount]
    invoices_total: int
    invoices_requiring_review: int
    validation_errors_by_rule: list[RuleCount]
    active_jobs: int
    failed_jobs: int
    llm_requests: int
    llm_tokens_in: int
    llm_tokens_out: int
    llm_429_count: int
    verification_runs: int
    embedded_chunks: int
