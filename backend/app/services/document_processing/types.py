"""Per-page output of the processing pipeline. Maps 1:1 to a document_pages row."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

PageMethod = Literal["digital", "ocr", "spreadsheet"]


@dataclass(slots=True)
class PageResult:
    page_number: int  # 1-based: PDF page, image frame, or sheet index
    method: PageMethod
    text: str = ""
    ocr_confidence: float | None = None  # mean line confidence 0..1, OCR pages only
    duration_ms: int = 0
    sheet_name: str | None = None
    error_code: str | None = None
    error_message: str | None = None
    # Heuristic inputs and other diagnostics (text/image coverage, DPI, rows). Logged, not shown to users.
    details: dict[str, Any] = field(default_factory=dict)
    # Spreadsheets only: parsed rows for deterministic column mapping. Not persisted.
    table: Any = None

    @property
    def char_count(self) -> int:
        return len(self.text)
