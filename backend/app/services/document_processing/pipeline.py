"""Entry point: turn a stored file into a stream of PageResults, dispatching on the detected type."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

from app.core.config import Settings
from app.services.document_processing.images import iter_image_pages
from app.services.document_processing.ocr import OcrEngine
from app.services.document_processing.pdf import iter_pdf_pages
from app.services.document_processing.spreadsheet import iter_spreadsheet_pages
from app.services.document_processing.types import PageResult


def extract_pages(path: Path, file_type: str, settings: Settings, ocr_engine: OcrEngine) -> Iterator[PageResult]:
    """Yield pages lazily. Raises ProcessingError for document-level failures (corrupt, encrypted...)."""
    if file_type == "pdf":
        return iter_pdf_pages(
            path,
            ocr_engine,
            batch_size=settings.pdf_batch_size,
            max_pages=settings.max_pdf_pages,
            ocr_dpi=settings.ocr_render_dpi,
            min_text_chars=settings.pdf_min_text_chars,
            max_pixels=settings.max_image_pixels,
        )
    if file_type in ("jpg", "png", "tiff"):
        return iter_image_pages(
            path, ocr_engine, max_pixels=settings.max_image_pixels, max_frames=settings.max_pdf_pages
        )
    if file_type in ("xlsx", "xls", "csv"):
        return iter_spreadsheet_pages(
            path, file_type, max_rows=settings.max_spreadsheet_rows, max_cells=settings.max_spreadsheet_cells
        )
    raise ValueError(f"unsupported file type: {file_type}")
