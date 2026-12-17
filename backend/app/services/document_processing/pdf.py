"""PDF text extraction, page by page with bounded memory, choosing digital text or OCR per page.

Memory: pages are loaded one at a time and released after use; the document is closed and reopened
every `batch_size` pages and MuPDF's object store is shrunk, so a 1,000-page file never sits in memory.

Per-page decision (documented in docs/decisions.md, ADR-020):
  usable_chars   = letters and digits in the text layer
  garbage_ratio  = share of U+FFFD / private-use characters (broken font encodings)
  image_coverage = area of placed images / page area (capped at 1)
  text_coverage  = area of text blocks / page area
  -> "digital" when usable_chars >= PDF_MIN_TEXT_CHARS and garbage_ratio < 0.10,
     unless the page is image-dominated (image_coverage >= 0.5) with a thin text layer
     (usable_chars < 200 and text_coverage < 0.05), which is a scan with a stamp or header.
  -> otherwise "ocr": render at OCR_RENDER_DPI, preprocess, OCR.
A scanned page that carries a real OCR text layer (searchable PDF) keeps that text and is not re-OCRed.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Iterator
from pathlib import Path

import numpy as np
import pymupdf

from app.services.document_processing.errors import ErrorCode, ProcessingError
from app.services.document_processing.ocr import OcrEngine, OcrError
from app.services.document_processing.preprocess import preprocess
from app.services.document_processing.types import PageResult

log = logging.getLogger(__name__)

GARBAGE_MAX_RATIO = 0.10
IMAGE_DOMINATED = 0.5
THIN_TEXT_CHARS = 200
THIN_TEXT_COVERAGE = 0.05
# A page mostly covered by images with only a little text area (a digital header or footer over a scanned
# body) is OCRed whole: the digital text alone would miss the body.
HYBRID_TEXT_COVERAGE = 0.15
# Below this, a page is too large to render within the pixel budget and is reported, not OCRed.
MIN_RENDER_DPI = 50


def _page_metrics(page: pymupdf.Page, text: str) -> dict[str, float]:
    area = abs(page.rect) or 1.0
    usable = sum(ch.isalnum() for ch in text)
    garbage = sum(ch == "�" or 0xE000 <= ord(ch) <= 0xF8FF for ch in text)
    text_area = sum(abs(pymupdf.Rect(b[:4]) & page.rect) for b in page.get_text("blocks") if b[6] == 0 and b[4].strip())
    image_area = 0.0
    for info in page.get_image_info():
        image_area += abs(pymupdf.Rect(info["bbox"]) & page.rect)
    return {
        "usable_chars": usable,
        "garbage_ratio": round(garbage / max(len(text), 1), 4),
        "text_coverage": round(min(text_area / area, 1.0), 4),
        "image_coverage": round(min(image_area / area, 1.0), 4),
    }


def choose_method(metrics: dict[str, float], min_text_chars: int) -> str:
    usable = metrics["usable_chars"]
    if usable < min_text_chars or metrics["garbage_ratio"] >= GARBAGE_MAX_RATIO:
        return "ocr"
    if (
        metrics["image_coverage"] >= IMAGE_DOMINATED
        and usable < THIN_TEXT_CHARS
        and metrics["text_coverage"] < THIN_TEXT_COVERAGE
    ):
        return "ocr"
    if metrics["image_coverage"] >= IMAGE_DOMINATED and metrics["text_coverage"] < HYBRID_TEXT_COVERAGE:
        return "ocr"
    return "digital"


def render_dpi(page_rect: pymupdf.Rect, dpi: int, max_pixels: int) -> int:
    """The DPI to render at so the page stays within max_pixels (a 200-inch page at 200 DPI is 1.6 GP)."""
    area_px = (page_rect.width / 72 * dpi) * (page_rect.height / 72 * dpi)
    if area_px <= max_pixels:
        return dpi
    return int(dpi * (max_pixels / area_px) ** 0.5)


def _ocr_page(page: pymupdf.Page, engine: OcrEngine, dpi: int, result: PageResult, max_pixels: int) -> None:
    dpi = render_dpi(page.rect, dpi, max_pixels)
    if dpi < MIN_RENDER_DPI:
        # So large that even a coarse render would exceed the budget; text at this scale is unreadable anyway.
        result.error_code = ErrorCode.IMAGE_TOO_LARGE.value
        result.error_message = "Page is too large to OCR"
        return
    pix = page.get_pixmap(dpi=dpi, colorspace=pymupdf.csGRAY, alpha=False)
    try:
        arr = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width)
        cleaned, info = preprocess(arr, dpi=dpi, max_pixels=max_pixels)
    finally:
        del pix
    result.details.update(render_dpi=dpi, skew_deg=info.skew_deg)
    ocr = engine.recognize_array(cleaned)
    result.text = ocr.text
    result.ocr_confidence = round(ocr.mean_confidence, 4) if ocr.mean_confidence is not None else None


def open_pdf(path: Path) -> pymupdf.Document:
    try:
        doc = pymupdf.open(path, filetype="pdf")
    except (pymupdf.FileDataError, RuntimeError, ValueError) as exc:
        raise ProcessingError(ErrorCode.CORRUPT_FILE, "PDF is corrupt or unreadable") from exc
    if doc.needs_pass or doc.is_encrypted:
        doc.close()
        raise ProcessingError(ErrorCode.PASSWORD_PROTECTED, "PDF is password-protected")
    return doc


def pdf_was_repaired(path: Path) -> bool:
    """True when MuPDF had to rebuild a damaged file (e.g. truncated) to open it; content may be missing."""
    with open_pdf(path) as doc:
        return bool(doc.is_repaired)


def pdf_page_count(path: Path) -> int:
    with open_pdf(path) as doc:
        return doc.page_count


def iter_pdf_pages(
    path: Path,
    engine: OcrEngine,
    *,
    batch_size: int,
    max_pages: int,
    ocr_dpi: int,
    min_text_chars: int,
    max_pixels: int,
) -> Iterator[PageResult]:
    """Yield one PageResult per page. Page-level failures are recorded on the page, not raised."""
    total = pdf_page_count(path)
    if total == 0:
        raise ProcessingError(ErrorCode.CORRUPT_FILE, "PDF has no pages")
    if total > max_pages:
        raise ProcessingError(ErrorCode.TOO_MANY_PAGES, f"PDF has {total} pages; the limit is {max_pages}")

    for start in range(0, total, batch_size):
        with open_pdf(path) as doc:
            for index in range(start, min(start + batch_size, total)):
                started = time.perf_counter()
                result = PageResult(page_number=index + 1, method="digital")
                try:
                    page = doc.load_page(index)
                    text = page.get_text("text", sort=True).strip()
                    metrics = _page_metrics(page, text)
                    result.details.update(metrics)
                    result.method = choose_method(metrics, min_text_chars)  # type: ignore[assignment]
                    if result.method == "digital":
                        result.text = text
                    else:
                        _ocr_page(page, engine, ocr_dpi, result, max_pixels)
                    del page
                except OcrError as exc:
                    result.method = "ocr"
                    result.error_code, result.error_message = ErrorCode.OCR_FAILED.value, str(exc)
                except Exception:  # one bad page must not fail a 1,000-page document
                    log.exception("pdf page failed", extra={"page": index + 1})
                    result.error_code = ErrorCode.PAGE_FAILED.value
                    result.error_message = "Page could not be processed"
                result.duration_ms = int((time.perf_counter() - started) * 1000)
                yield result
        pymupdf.TOOLS.store_shrink(100)  # drop MuPDF's cached objects between batches
