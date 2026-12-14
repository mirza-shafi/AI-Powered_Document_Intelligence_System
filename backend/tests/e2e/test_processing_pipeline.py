"""Upload -> store -> extract pages (real RapidOCR) -> persist in a migrated disposable PostgreSQL database."""

import io
from decimal import Decimal
from pathlib import Path

import pytest
from openpyxl import Workbook
from sqlalchemy import func, select, text
from synthetic import SynthInvoice, degrade, text_image, write_pdf

from app.core.config import Settings
from app.models import Document, DocumentPage, Invoice, InvoiceLineItem
from app.repositories import documents as doc_repo
from app.repositories.invoices import replace_invoices
from app.services.document_processing.errors import ErrorCode, ProcessingError
from app.services.document_processing.file_validation import store_upload
from app.services.document_processing.rapidocr_engine import get_ocr_engine
from app.services.document_processing.service import process_document_text
from app.services.extraction.cache import NullCache
from app.services.extraction.service import extract_from_tables

pytestmark = pytest.mark.e2e


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(upload_dir=str(tmp_path / "uploads"), pdf_batch_size=2, ocr_render_dpi=150)


def _upload(settings: Settings, data: bytes, name: str) -> object:
    return store_upload(io.BytesIO(data), name, None, settings.upload_dir, settings.max_upload_bytes)


def test_hybrid_pdf_pages_persisted_and_searchable(migrated_session, settings: Settings, tmp_path: Path) -> None:
    a, b = SynthInvoice(number="INV-5101"), SynthInvoice(number="INV-5102", supplier="Blue Harbor Logistics")
    scan = degrade(text_image(b.lines()), angle=1.5, noise=0.01)
    pdf = write_pdf(tmp_path / "src.pdf", [("text", a.lines()), ("scan", scan), ("text", ["Notes page"] * 5)])
    stored = _upload(settings, pdf.read_bytes(), "batch.pdf")
    doc = doc_repo.create_document(migrated_session, stored)
    migrated_session.commit()

    summary = process_document_text(migrated_session, doc, settings, get_ocr_engine())
    assert (summary.pages, summary.digital_pages, summary.ocr_pages, summary.failed_pages) == (3, 2, 1, 0)

    rows = migrated_session.scalars(
        select(DocumentPage).where(DocumentPage.document_id == doc.id).order_by(DocumentPage.page_number)
    ).all()
    assert [r.method for r in rows] == ["digital", "ocr", "digital"]
    assert rows[1].ocr_confidence is not None and Decimal("0.8") < rows[1].ocr_confidence <= 1
    assert all(r.char_count == len(r.text or "") and r.duration_ms is not None for r in rows)
    assert migrated_session.get(Document, doc.id).page_count == 3

    # Full-text search over OCR output (generated tsvector + GIN index).
    hits = (
        migrated_session.execute(
            text(
                "SELECT page_number FROM document_pages"
                " WHERE document_id = :d AND text_search @@ plainto_tsquery('simple', :q)"
            ),
            {"d": doc.id, "q": "INV-5102"},
        )
        .scalars()
        .all()
    )
    assert hits == [2]


def test_reprocessing_replaces_pages(migrated_session, settings: Settings, tmp_path: Path) -> None:
    pdf = write_pdf(tmp_path / "r.pdf", [("text", SynthInvoice().lines())])
    doc = doc_repo.create_document(migrated_session, _upload(settings, pdf.read_bytes(), "r.pdf"))
    migrated_session.commit()
    engine = get_ocr_engine()
    process_document_text(migrated_session, doc, settings, engine)
    process_document_text(migrated_session, doc, settings, engine)
    count = migrated_session.scalar(
        select(func.count()).select_from(DocumentPage).where(DocumentPage.document_id == doc.id)
    )
    assert count == 1


def test_duplicate_upload_is_linked(migrated_session, settings: Settings, tmp_path: Path) -> None:
    data = write_pdf(tmp_path / "d.pdf", [("text", SynthInvoice().lines())]).read_bytes()
    first = doc_repo.create_document(migrated_session, _upload(settings, data, "d.pdf"))
    second = doc_repo.create_document(migrated_session, _upload(settings, data, "copy.pdf"))
    migrated_session.commit()
    assert second.duplicate_of_document_id == first.id and first.stored_path != second.stored_path


def test_corrupt_file_records_error_code(migrated_session, settings: Settings) -> None:
    # Passes upload checks (PDF magic bytes) but cannot be parsed.
    stored = _upload(settings, b"%PDF-1.7\n" + b"\x00broken" * 100, "broken.pdf")
    doc = doc_repo.create_document(migrated_session, stored)
    migrated_session.commit()
    with pytest.raises(ProcessingError) as exc:
        process_document_text(migrated_session, doc, settings, get_ocr_engine())
    assert exc.value.code == ErrorCode.CORRUPT_FILE
    fresh = migrated_session.get(Document, doc.id)
    migrated_session.refresh(fresh)
    assert fresh.error_code == "CORRUPT_FILE"
    assert (
        migrated_session.scalar(
            select(func.count()).select_from(DocumentPage).where(DocumentPage.document_id == doc.id)
        )
        == 0
    )


def test_workbook_pages_and_mapped_invoices_persisted(migrated_session, settings: Settings) -> None:
    wb = Workbook()
    ws = wb.active
    ws.title = "Invoices"
    ws.append(
        [
            "Invoice Number",
            "Invoice Date",
            "Supplier",
            "Description",
            "Qty",
            "Unit Price",
            "Amount",
            "Subtotal",
            "Tax",
            "Total",
            "Currency",
        ]
    )
    ws.append(["INV-7001", "2026-02-01", "Northwind Paper Co", "Paper", 2, 25.0, 50.0, 100.0, 10.0, 110.0, "USD"])
    ws.append(["", "", "", "Toner", 1, 50.0, 50.0, None, None, None, None])
    wb.create_sheet("Notes")["A1"] = "free text"
    buf = io.BytesIO()
    wb.save(buf)
    doc = doc_repo.create_document(migrated_session, _upload(settings, buf.getvalue(), "export.xlsx"))
    migrated_session.commit()

    summary = process_document_text(migrated_session, doc, settings, get_ocr_engine())
    pages = migrated_session.scalars(
        select(DocumentPage).where(DocumentPage.document_id == doc.id).order_by(DocumentPage.page_number)
    ).all()
    assert [(p.page_number, p.sheet_name, p.method) for p in pages] == [
        (1, "Invoices", "spreadsheet"),
        (2, "Notes", "spreadsheet"),
    ]

    tables = [(i + 1, t) for i, t in enumerate(summary.tables) if t.name == "Invoices"]
    extraction = extract_from_tables(tables, None, NullCache(), settings)
    replace_invoices(migrated_session, doc.id, extraction.outcomes)
    migrated_session.commit()

    inv = migrated_session.scalars(select(Invoice).where(Invoice.document_id == doc.id)).one()
    assert (inv.invoice_number, inv.total, inv.currency, inv.sheet_name, inv.row_start, inv.row_end) == (
        "INV-7001",
        Decimal("110.0000"),
        "USD",
        "Invoices",
        2,
        3,
    )
    assert inv.invoice_number_normalized == "INV7001" and inv.extraction_method == "column_mapping"
    assert inv.duplicate_key == "northwind paper|INV7001|110"
    items = migrated_session.scalars(
        select(InvoiceLineItem).where(InvoiceLineItem.invoice_id == inv.id).order_by(InvoiceLineItem.line_number)
    ).all()
    assert [(i.description, i.amount, i.source_row) for i in items] == [
        ("Paper", Decimal("50.0000"), 2),
        ("Toner", Decimal("50.0000"), 3),
    ]
    assert inv.field_evidence["total"] == {"snippet": "110", "sheet": "Invoices", "row": 2}
