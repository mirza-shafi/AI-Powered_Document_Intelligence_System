"""Extraction data shapes.

LlmInvoice: exactly what the model returns (amounts and dates as strings, so nothing passes through
binary floats). It is validated with Pydantic and mirrored by INVOICE_JSON_SCHEMA for strict mode.

ExtractedInvoice: the normalised result (Decimal, date, ISO currency), produced by the extractor or
by spreadsheet column mapping. Anything missing or not supported by the source text is None.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

HEADER_FIELDS = (
    "invoice_number",
    "invoice_date",
    "supplier_name",
    "customer_name",
    "subtotal",
    "tax",
    "total",
    "currency",
)
EvidenceField = Literal[
    "invoice_number", "invoice_date", "supplier_name", "customer_name", "subtotal", "tax", "total", "currency"
]


class LlmLineItem(BaseModel):
    model_config = ConfigDict(extra="forbid")
    description: str | None
    quantity: str | None
    unit_price: str | None
    amount: str | None
    page: int | None


class LlmEvidence(BaseModel):
    model_config = ConfigDict(extra="forbid")
    field: EvidenceField
    page: int | None
    snippet: str = Field(max_length=500)


class LlmInvoice(BaseModel):
    model_config = ConfigDict(extra="forbid")
    invoice_number: str | None
    invoice_date: str | None
    invoice_date_raw: str | None
    supplier_name: str | None
    customer_name: str | None
    subtotal: str | None
    tax: str | None
    total: str | None
    currency: str | None
    line_items: list[LlmLineItem] = Field(max_length=500)
    evidence: list[LlmEvidence] = Field(max_length=50)
    uncertain_fields: list[EvidenceField] = Field(max_length=8)


def _nullable(t: str, description: str | None = None) -> dict:
    out: dict = {"type": [t, "null"]}
    if description:
        out["description"] = description
    return out


_FIELD_ENUM = {"type": "string", "enum": list(HEADER_FIELDS)}
_AMOUNT = "Plain decimal as printed, digits and one dot, no currency symbol or thousands separator, e.g. 1234.50"

# Strict structured-output schema: every property required, additionalProperties false, nulls explicit.
INVOICE_JSON_SCHEMA: dict = {
    "type": "object",
    "properties": {
        "invoice_number": _nullable("string", "Invoice number exactly as printed"),
        "invoice_date": _nullable("string", "YYYY-MM-DD only when the printed date is unambiguous, else null"),
        "invoice_date_raw": _nullable("string", "The invoice date exactly as printed"),
        "supplier_name": _nullable("string", "Issuer / seller of the invoice"),
        "customer_name": _nullable("string", "Bill-to / buyer"),
        "subtotal": _nullable("string", _AMOUNT),
        "tax": _nullable("string", _AMOUNT),
        "total": _nullable("string", _AMOUNT),
        "currency": _nullable("string", "ISO 4217 code if printed or unambiguous from the symbol, else null"),
        "line_items": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "description": _nullable("string"),
                    "quantity": _nullable("string", _AMOUNT),
                    "unit_price": _nullable("string", _AMOUNT),
                    "amount": _nullable("string", _AMOUNT),
                    "page": _nullable("integer", "Page number the line appears on"),
                },
                "required": ["description", "quantity", "unit_price", "amount", "page"],
                "additionalProperties": False,
            },
        },
        "evidence": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "field": _FIELD_ENUM,
                    "page": _nullable("integer"),
                    "snippet": {"type": "string", "description": "Short verbatim text the value was read from"},
                },
                "required": ["field", "page", "snippet"],
                "additionalProperties": False,
            },
        },
        "uncertain_fields": {"type": "array", "items": _FIELD_ENUM},
    },
    "required": [
        "invoice_number",
        "invoice_date",
        "invoice_date_raw",
        "supplier_name",
        "customer_name",
        "subtotal",
        "tax",
        "total",
        "currency",
        "line_items",
        "evidence",
        "uncertain_fields",
    ],
    "additionalProperties": False,
}


@dataclass(slots=True)
class LineItem:
    description: str | None = None
    quantity: Decimal | None = None
    unit_price: Decimal | None = None
    amount: Decimal | None = None
    source_page: int | None = None
    source_sheet: str | None = None
    source_row: int | None = None


@dataclass(slots=True)
class Evidence:
    page: int | None
    snippet: str
    sheet: str | None = None
    row: int | None = None


@dataclass(slots=True)
class ExtractedInvoice:
    invoice_number: str | None = None
    invoice_date: date | None = None
    invoice_date_raw: str | None = None
    supplier_name: str | None = None
    customer_name: str | None = None
    subtotal: Decimal | None = None
    tax: Decimal | None = None
    total: Decimal | None = None
    currency: str | None = None
    line_items: list[LineItem] = field(default_factory=list)
    evidence: dict[str, Evidence] = field(default_factory=dict)
    # Fields the model marked uncertain, or that failed parsing / grounding and were set to None.
    uncertain_fields: set[str] = field(default_factory=set)
    ungrounded_fields: set[str] = field(default_factory=set)
    # Values as printed, before parsing (amounts, date, currency). Lets validation tell
    # "missing" apart from "present but not a valid number/date/code".
    raw_values: dict[str, str] = field(default_factory=dict)
    date_ambiguous: bool = False
    # Source location
    page_start: int | None = None
    page_end: int | None = None
    sheet_name: str | None = None
    row_start: int | None = None
    row_end: int | None = None
    extraction_method: Literal["llm", "column_mapping"] = "llm"
