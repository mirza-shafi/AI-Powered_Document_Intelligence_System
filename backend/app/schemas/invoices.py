from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Any

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from app.schemas.documents import ORM

# Money and quantities: exact decimals, serialised as strings so no client sees binary floats.
Amount = Annotated[Decimal, Field(max_digits=18, decimal_places=4)]
ShortText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=255)]


class LineItemOut(ORM):
    id: int
    line_number: int
    description: str | None
    quantity: Decimal | None
    unit_price: Decimal | None
    amount: Decimal | None
    source_page: int | None
    source_sheet: str | None
    source_row: int | None


class ValidationErrorOut(ORM):
    id: int
    invoice_id: uuid.UUID
    line_item_id: int | None
    rule_code: str
    severity: str
    field: str | None
    expected: str | None
    actual: str | None
    message: str
    created_at: datetime


class InvoiceOut(ORM):
    id: uuid.UUID
    document_id: uuid.UUID
    sequence_in_document: int
    page_start: int | None
    page_end: int | None
    sheet_name: str | None
    row_start: int | None
    row_end: int | None
    invoice_number: str | None
    invoice_date: date | None
    supplier_name: str | None
    customer_name: str | None
    subtotal: Decimal | None
    tax: Decimal | None
    total: Decimal | None
    currency: str | None
    field_evidence: dict[str, Any] | None
    extraction_method: str | None
    llm_model: str | None
    prompt_version: str | None
    requires_review: bool
    review_reasons: list[str] = []
    version: int
    created_at: datetime
    updated_at: datetime
    line_items: list[LineItemOut] = []
    validation_errors: list[ValidationErrorOut] = []


class InvoiceFieldChanges(BaseModel):
    """Only fields present in the request are changed; send null to clear a field."""

    model_config = ConfigDict(extra="forbid")

    invoice_number: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=128)] | None = None
    invoice_date: date | None = None
    supplier_name: ShortText | None = None
    customer_name: ShortText | None = None
    subtotal: Amount | None = None
    tax: Amount | None = None
    total: Amount | None = None
    currency: Annotated[str, StringConstraints(pattern=r"^[A-Z]{3}$")] | None = None


class LineItemChange(BaseModel):
    """id given: update (or delete) that line. id omitted: add a new line."""

    model_config = ConfigDict(extra="forbid")

    id: int | None = None
    delete: bool = False
    description: Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)] | None = None
    quantity: Amount | None = None
    unit_price: Amount | None = None
    amount: Amount | None = None

    @model_validator(mode="after")
    def _delete_needs_id(self) -> LineItemChange:
        if self.delete and self.id is None:
            raise ValueError("delete requires id")
        return self


class InvoiceCorrection(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version: int = Field(ge=1, description="The invoice version the client edited (optimistic locking)")
    changes: InvoiceFieldChanges = Field(default_factory=InvoiceFieldChanges)
    line_items: list[LineItemChange] = Field(default_factory=list, max_length=500)
    corrected_by: Annotated[str, StringConstraints(strip_whitespace=True, max_length=128)] | None = None
    reason: Annotated[str, StringConstraints(strip_whitespace=True, max_length=1000)] | None = None
    confirm_extraction: bool = Field(
        False,
        description="A person checked the extraction flags (ambiguous boundaries, truncated input, uncertain "
        "values) and the values as shown are right. Clears EXTRACTION_NEEDS_REVIEW; recorded in correction history.",
    )


class CorrectionOut(ORM):
    id: int
    invoice_id: uuid.UUID
    line_item_id: int | None
    field_name: str
    old_value: str | None
    new_value: str | None
    corrected_by: str | None
    reason: str | None
    invoice_version: int
    created_at: datetime
