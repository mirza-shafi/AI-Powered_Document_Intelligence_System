from datetime import date
from decimal import Decimal

import pytest

from app.core.config import Settings
from app.services.document_processing.spreadsheet import SheetTable, _collect, _RowBudget
from app.services.extraction.cache import MemoryCache
from app.services.extraction.column_mapping import map_header, map_sheet
from app.services.extraction.service import extract_from_tables

pytestmark = pytest.mark.unit


def _table(rows: list[list[str]], start: int = 1, name: str = "Sheet1") -> SheetTable:
    return SheetTable(name=name, rows=[(start + i, r) for i, r in enumerate(rows)])


def test_header_synonyms() -> None:
    cols = map_header(["Inv #", "Invoice_Date", "Vendor Name", "Bill To", "Net Amount", "VAT", "Grand Total", "CCY"])
    assert cols == {
        "invoice_number": 0,
        "invoice_date": 1,
        "supplier_name": 2,
        "customer_name": 3,
        "subtotal": 4,
        "tax": 5,
        "total": 6,
        "currency": 7,
    }


def test_one_row_per_invoice_with_title_rows() -> None:
    table = _table(
        [
            ["Supplier export"],
            ["Invoice No", "Date", "Supplier", "Customer", "Subtotal", "Tax", "Total", "Currency"],
            ["INV-1", "2026-01-15", "Northwind Paper Co", "Example Retail", "100.00", "10.00", "110.00", "usd"],
            ["INV-2", "16/01/2026", "Blue Harbor", "Example Retail", "1,000.00", "50.00", "1,050.00", "EUR"],
        ]
    )
    result = map_sheet(table)
    assert result.mapped and result.header_row == 2
    a, b = result.invoices
    assert (a.invoice_number, a.invoice_date, a.total, a.currency) == (
        "INV-1",
        date(2026, 1, 15),
        Decimal("110.00"),
        "USD",
    )
    assert (a.sheet_name, a.row_start, a.row_end) == ("Sheet1", 3, 3)
    assert b.total == Decimal("1050.00") and b.invoice_date == date(2026, 1, 16)
    assert a.evidence["total"].row == 3 and a.extraction_method == "column_mapping"


def test_amount_column_is_total_when_no_line_columns() -> None:
    result = map_sheet(_table([["Invoice Number", "Amount"], ["INV-9", "42.00"]]))
    assert result.mapped and result.invoices[0].total == Decimal("42.00")


def test_line_item_rows_grouped_by_invoice() -> None:
    table = _table(
        [
            ["Invoice Number", "Supplier", "Description", "Qty", "Unit Price", "Amount", "Total"],
            ["INV-1", "Northwind", "Paper", "2", "25.00", "50.00", "110.00"],
            ["", "", "Toner", "1", "50.00", "50.00", ""],
            ["INV-1", "Northwind", "Stapler", "1", "10.00", "10.00", "110.00"],
            ["INV-2", "Blue Harbor", "Freight", "1", "40.00", "40.00", "44.00"],
        ]
    )
    result = map_sheet(table)
    inv1, inv2 = result.invoices
    assert [li.description for li in inv1.line_items] == ["Paper", "Toner", "Stapler"]
    assert [li.source_row for li in inv1.line_items] == [2, 3, 4]
    assert (inv1.row_start, inv1.row_end) == (2, 4)
    assert inv1.total == Decimal("110.00") and inv2.total == Decimal("44.00")
    assert not inv1.uncertain_fields and result.repeated_from_row == {}


def test_number_repeated_further_down_is_a_separate_record() -> None:
    # Phase 4 change: a non-adjacent repeat used to be merged into the first invoice, which hid duplicates.
    table = _table(
        [
            ["Invoice Number", "Supplier", "Description", "Qty", "Unit Price", "Amount", "Total"],
            ["INV-1", "Northwind", "Paper", "2", "25.00", "50.00", "110.00"],
            ["INV-2", "Blue Harbor", "Freight", "1", "40.00", "40.00", "44.00"],
            ["INV-1", "Northwind", "Late line", "1", "0.00", "0.00", "110.00"],
        ]
    )
    result = map_sheet(table)
    assert [(i.invoice_number, i.row_start, i.row_end) for i in result.invoices] == [
        ("INV-1", 2, 2),
        ("INV-2", 3, 3),
        ("INV-1", 4, 4),
    ]
    assert result.repeated_from_row == {2: 2}


def test_repeated_rows_in_one_row_per_invoice_sheet() -> None:
    table = _table([["Invoice Number", "Total"], ["INV-1", "110.00"], ["INV-1", "120.00"]])
    result = map_sheet(table)
    assert [i.total for i in result.invoices] == [Decimal("110.00"), Decimal("120.00")]
    assert result.repeated_from_row == {1: 2}
    outcomes = extract_from_tables([(1, table)], None, MemoryCache(), Settings()).outcomes
    assert outcomes[0].review_reasons == []
    assert outcomes[1].review_reasons == ["invoice number already appears on row 2 of sheet 'Sheet1'"]


def test_ambiguous_and_bad_values() -> None:
    table = _table([["Invoice Number", "Date", "Total", "Currency"], ["INV-1", "03/04/2026", "n/a", "dollars"]])
    inv = map_sheet(table).invoices[0]
    assert inv.invoice_date is None and inv.date_ambiguous
    assert inv.total is None and inv.currency is None
    assert {"invoice_date", "total", "currency"} <= inv.uncertain_fields


def test_mapping_fails_without_invoice_number_column() -> None:
    result = map_sheet(_table([["Name", "Notes"], ["x", "y"]]))
    assert not result.mapped and result.reason


def test_failed_mapping_without_llm_reports_error() -> None:
    out = extract_from_tables([(1, _table([["Name", "Notes"], ["x", "y"]]))], None, MemoryCache(), Settings())
    assert out.outcomes[0].invoice is None and out.outcomes[0].error_code == "LLM_NOT_CONFIGURED"


def test_mapped_tables_need_no_llm() -> None:
    table = _table([["Invoice Number", "Total"], ["INV-1", "1.00"], ["INV-2", "2.00"]])
    out = extract_from_tables([(1, table)], None, MemoryCache(), Settings())
    assert [o.invoice.invoice_number for o in out.outcomes] == ["INV-1", "INV-2"]
    assert out.usage.requests == 0


def test_numeric_cells_are_exact_and_text_cells_with_one_group_of_three_are_flagged() -> None:
    header = ["Invoice No", "Description", "Qty", "Unit Price", "Amount", "Total"]
    rows = [
        (1, header),
        (2, ["INV-1", "Cable ties", 2.5, 0.125, 0.31, 1.125]),  # numbers as stored in a workbook
        (3, ["INV-2", "Paper", "2", "1.250", "2.50", "2.50"]),  # text: 1.250 could be 1250
    ]
    table = _collect("Sheet1", rows, _RowBudget(100))
    first, second = map_sheet(table).invoices
    assert first.line_items[0].unit_price == Decimal("0.125") and first.total == Decimal("1.125")
    assert not first.uncertain_fields
    assert second.line_items[0].unit_price == Decimal("1250") and "line_items" in second.uncertain_fields
