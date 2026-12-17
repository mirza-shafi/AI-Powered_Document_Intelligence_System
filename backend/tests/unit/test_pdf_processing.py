from pathlib import Path

import pytest
from synthetic import SynthInvoice, degrade, text_image, write_pdf

from app.services.document_processing.errors import ErrorCode, ProcessingError
from app.services.document_processing.ocr import OcrEngine, OcrError, OcrLine, OcrResult
from app.services.document_processing.pdf import choose_method, iter_pdf_pages, pdf_was_repaired

pytestmark = pytest.mark.unit


class FakeOcr(OcrEngine):
    """Counts calls; returns fixed text. The real engine is covered in test_ocr_images.py."""

    name = "fake"

    def __init__(self, fail_on: set[int] | None = None) -> None:
        self.calls = 0
        self.fail_on = fail_on or set()

    def recognize(self, image: bytes) -> OcrResult:
        raise NotImplementedError

    def recognize_array(self, arr) -> OcrResult:
        self.calls += 1
        if self.calls in self.fail_on:
            raise OcrError("OCR_FAILED", "synthetic failure")
        return OcrResult(lines=[OcrLine("OCR TEXT INV-9", 0.8)], engine=self.name)


def _iter(path: Path, engine: OcrEngine, **kw):
    opts = dict(batch_size=2, max_pages=100, ocr_dpi=100, min_text_chars=30, max_pixels=60_000_000) | kw
    return list(iter_pdf_pages(path, engine, **opts))


def test_digital_pages_are_not_ocred(tmp_path: Path) -> None:
    inv = SynthInvoice()
    path = write_pdf(tmp_path / "d.pdf", [("text", inv.lines()), ("text", inv.lines())])
    engine = FakeOcr()
    pages = _iter(path, engine)
    assert [p.method for p in pages] == ["digital", "digital"]
    assert engine.calls == 0
    assert "INV-1001" in pages[0].text and "Total: 110.00 USD" in pages[0].text
    assert pages[0].char_count == len(pages[0].text) and pages[0].ocr_confidence is None
    assert pages[0].details["image_coverage"] == 0


def test_hybrid_pdf_ocrs_only_scanned_pages(tmp_path: Path) -> None:
    inv = SynthInvoice()
    scan = degrade(text_image(inv.lines()), noise=0.01)
    path = write_pdf(tmp_path / "h.pdf", [("text", inv.lines()), ("scan", scan), ("text", inv.lines())])
    engine = FakeOcr()
    pages = _iter(path, engine)
    assert [p.method for p in pages] == ["digital", "ocr", "digital"]
    assert engine.calls == 1
    assert pages[1].text == "OCR TEXT INV-9" and pages[1].ocr_confidence == 0.8
    assert pages[1].details["image_coverage"] > 0.9


def test_page_level_ocr_failure_does_not_stop_document(tmp_path: Path) -> None:
    img = text_image(["scanned"])
    path = write_pdf(tmp_path / "s.pdf", [("scan", img), ("scan", img), ("scan", img)])
    pages = _iter(path, FakeOcr(fail_on={2}))
    assert [p.error_code for p in pages] == [None, "OCR_FAILED", None]
    assert [p.page_number for p in pages] == [1, 2, 3]


def test_batches_cover_every_page_once(tmp_path: Path) -> None:
    path = write_pdf(tmp_path / "many.pdf", [("text", [f"Page {i} " + "lorem ipsum " * 5]) for i in range(1, 8)])
    pages = _iter(path, FakeOcr(), batch_size=3)
    assert [p.page_number for p in pages] == list(range(1, 8))
    assert all(f"Page {p.page_number} " in p.text for p in pages)


def test_password_protected_pdf(tmp_path: Path) -> None:
    path = write_pdf(tmp_path / "p.pdf", [("text", ["secret " * 20])], password="synthetic")
    with pytest.raises(ProcessingError) as exc:
        _iter(path, FakeOcr())
    assert exc.value.code == ErrorCode.PASSWORD_PROTECTED


def test_corrupt_pdf(tmp_path: Path) -> None:
    path = tmp_path / "c.pdf"
    path.write_bytes(b"%PDF-1.7\n" + b"\x00garbage" * 50)
    with pytest.raises(ProcessingError) as exc:
        _iter(path, FakeOcr())
    assert exc.value.code == ErrorCode.CORRUPT_FILE


def test_truncated_pdf_is_reported_as_repaired(tmp_path: Path) -> None:
    whole = write_pdf(tmp_path / "w.pdf", [("text", SynthInvoice().lines())])
    cut = tmp_path / "t.pdf"
    cut.write_bytes(whole.read_bytes()[: whole.stat().st_size * 2 // 3])
    assert pdf_was_repaired(whole) is False
    assert pdf_was_repaired(cut) is True


def test_page_limit(tmp_path: Path) -> None:
    path = write_pdf(tmp_path / "l.pdf", [("text", ["x " * 40])] * 3)
    with pytest.raises(ProcessingError) as exc:
        _iter(path, FakeOcr(), max_pages=2)
    assert exc.value.code == ErrorCode.TOO_MANY_PAGES


@pytest.mark.parametrize(
    "metrics,expected",
    [
        ({"usable_chars": 500, "garbage_ratio": 0, "text_coverage": 0.3, "image_coverage": 0}, "digital"),
        ({"usable_chars": 5, "garbage_ratio": 0, "text_coverage": 0.0, "image_coverage": 1.0}, "ocr"),
        ({"usable_chars": 0, "garbage_ratio": 0, "text_coverage": 0, "image_coverage": 0}, "ocr"),
        # Broken font encoding: lots of characters but mostly replacement glyphs.
        ({"usable_chars": 400, "garbage_ratio": 0.4, "text_coverage": 0.3, "image_coverage": 0}, "ocr"),
        # Scan with a small digital stamp: image-dominated, thin text layer.
        ({"usable_chars": 60, "garbage_ratio": 0, "text_coverage": 0.01, "image_coverage": 0.95}, "ocr"),
        # Searchable scan (scan + full OCR text layer): keep the existing text.
        ({"usable_chars": 1500, "garbage_ratio": 0, "text_coverage": 0.4, "image_coverage": 1.0}, "digital"),
        # Digital header over a scanned body: plenty of header text, but little text area on a full-page image.
        ({"usable_chars": 400, "garbage_ratio": 0, "text_coverage": 0.08, "image_coverage": 0.85}, "ocr"),
    ],
)
def test_choose_method_heuristic(metrics: dict, expected: str) -> None:
    assert choose_method(metrics, min_text_chars=30) == expected


def test_render_dpi_keeps_huge_pages_within_the_pixel_budget() -> None:
    import pymupdf

    from app.services.document_processing.pdf import render_dpi

    a4 = pymupdf.Rect(0, 0, 595, 842)
    assert render_dpi(a4, 200, 60_000_000) == 200  # normal pages are untouched
    huge = pymupdf.Rect(0, 0, 200 * 72, 200 * 72)  # 200 x 200 inches
    dpi = render_dpi(huge, 200, 60_000_000)
    assert dpi < 200 and (200 * dpi) ** 2 <= 60_000_000


def test_page_too_large_to_render_is_reported_not_rendered(tmp_path) -> None:
    import pymupdf

    path = tmp_path / "huge.pdf"
    doc = pymupdf.open()
    doc.new_page(width=14_000, height=14_000)  # blank, so it goes to OCR; ~194 inches per side
    doc.save(path)
    engine = FakeOcr()
    [page] = _iter(path, engine, ocr_dpi=200, max_pixels=1_000_000)
    assert page.error_code == "IMAGE_TOO_LARGE" and engine.calls == 0
