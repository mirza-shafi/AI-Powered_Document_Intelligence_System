from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, model_validator

Outcome = Literal["matched", "needs_review", "unmatched_left", "unmatched_right", "duplicate_left", "duplicate_right"]


class VerificationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    left_document_id: uuid.UUID
    right_document_id: uuid.UUID

    @model_validator(mode="after")
    def _distinct(self) -> VerificationRequest:
        if self.left_document_id == self.right_document_id:
            raise ValueError("choose two different documents")
        return self


class VerificationRunOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    kind: Literal["pdf_pdf", "pdf_spreadsheet"]
    status: Literal["queued", "processing", "completed", "failed"]
    left_document_id: uuid.UUID
    right_document_id: uuid.UUID
    left_document_name: str | None = None
    right_document_name: str | None = None
    config: dict[str, Any]
    summary: dict[str, Any] | None
    error_message: str | None
    created_at: datetime
    finished_at: datetime | None


class Discrepancy(BaseModel):
    field: str
    kind: Literal["mismatch", "missing_left", "missing_right"]
    left: str | None
    right: str | None


class VerificationResultOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    outcome: Outcome
    left_invoice_id: uuid.UUID | None
    right_invoice_id: uuid.UUID | None
    score: float | None
    score_breakdown: dict[str, float] | None
    discrepancies: list[Discrepancy] | None
    left_ref: dict[str, Any] | None
    right_ref: dict[str, Any] | None
    requires_review: bool
