import datetime as dt
import io
from pathlib import Path

import pytest
from openpyxl import Workbook

from app.services.document_processing.errors import ErrorCode, ProcessingError
from app.services.document_processing.spreadsheet import (
    cell_to_str,
    detect_delimiter,
    iter_spreadsheet_pages,
)

pytestmark = pytest.mark.unit


def _pages(path: Path, ftype: str, max_rows: int = 1000):
    return list(iter_spreadsheet_pages(path, ftype, max_rows=max_rows))


def test_xlsx_all_sheets_with_row_numbers(tmp_path: Path) -> None:
    wb = Workbook()
    ws = wb.active
    ws.title = "January"
    ws.append(["Monthly export"])  # row 1: title
    ws.append([])  # row 2: blank
    ws.append(["Invoice Number", "Date", "Total"])  # row 3
    ws.append(["INV-1", dt.datetime(2026, 1, 15), 110.0])  # row 4
    ws.append(["INV-2", dt.date(2026, 1, 16), 99.99])  # row 5
    ws2 = wb.create_sheet("February")
    ws2["B2"] = "Invoice Number"
    ws2["B3"] = "INV-3"
    wb.create_sheet("Empty")
    path = tmp_path / "book.xlsx"
    wb.save(path)

    pages = _pages(path, "xlsx")
    assert [(p.page_number, p.sheet_name, p.method) for p in pages] == [
        (1, "January", "spreadsheet"),
        (2, "February", "spreadsheet"),
        (3, "Empty", "spreadsheet"),
    ]
    jan = pages[0].table
    assert [n for n, _ in jan.rows] == [1, 3, 4, 5]
    assert jan.rows[2] == (4, ["INV-1", "2026-01-15", "110"])
    assert jan.rows[3][1] == ["INV-2", "2026-01-16", "99.99"]
    assert pages[1].table.rows == [(2, ["", "Invoice Number"]), (3, ["", "INV-3"])]
    assert "Row 4: INV-1 | 2026-01-15 | 110" in pages[0].text
    assert pages[2].table.rows == [] and pages[2].text == ""


def test_xls_parsed_with_dates(tmp_path: Path) -> None:
    import xlwt

    book = xlwt.Workbook()
    sheet = book.add_sheet("Ledger")
    date_style = xlwt.easyxf(num_format_str="YYYY-MM-DD")
    for col, head in enumerate(["Invoice No", "Invoice Date", "Amount"]):
        sheet.write(0, col, head)
    sheet.write(1, 0, "INV-77")
    sheet.write(1, 1, dt.datetime(2026, 3, 2), date_style)
    sheet.write(1, 2, 1234.5)
    book.add_sheet("Second").write(4, 0, "late row")
    path = tmp_path / "legacy.xls"
    book.save(str(path))

    pages = _pages(path, "xls")
    assert [p.sheet_name for p in pages] == ["Ledger", "Second"]
    assert pages[0].table.rows[1] == (2, ["INV-77", "2026-03-02", "1234.5"])
    assert pages[1].table.rows == [(5, ["late row"])]


def test_corrupt_xlsx(tmp_path: Path) -> None:
    wb = Workbook()
    buf = io.BytesIO()
    wb.save(buf)
    path = tmp_path / "broken.xlsx"
    path.write_bytes(buf.getvalue()[:300])
    with pytest.raises(ProcessingError) as exc:
        _pages(path, "xlsx")
    assert exc.value.code == ErrorCode.CORRUPT_FILE


def test_corrupt_xls(tmp_path: Path) -> None:
    path = tmp_path / "broken.xls"
    path.write_bytes(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x00" * 600)
    with pytest.raises(ProcessingError) as exc:
        _pages(path, "xls")
    assert exc.value.code == ErrorCode.CORRUPT_FILE


@pytest.mark.parametrize(
    "content,encoding,delimiter",
    [
        ("Invoice Number,Supplier,Total\nINV-1,Café Lumière,10.00\n", "utf-8", ","),
        ("Invoice Number;Supplier;Total\nINV-1;Café Lumière;10,00\n", "cp1252", ";"),
        ("Invoice Number\tSupplier\tTotal\nINV-1\tCafé Lumière\t10.00\n", "utf-16", "\t"),
        ("﻿Invoice Number|Supplier|Total\nINV-1|Café Lumière|10.00\n", "utf-8", "|"),
    ],
)
def test_csv_encoding_and_delimiter_detection(tmp_path: Path, content: str, encoding: str, delimiter: str) -> None:
    path = tmp_path / "data.csv"
    path.write_bytes(content.encode(encoding))
    [page] = _pages(path, "csv")
    assert page.details["delimiter"] == delimiter
    assert page.sheet_name == "csv"
    assert page.table.rows[0] == (1, ["Invoice Number", "Supplier", "Total"])
    assert page.table.rows[1][1][1] == "Café Lumière"


def test_csv_quoted_multiline_fields_keep_record_numbers(tmp_path: Path) -> None:
    path = tmp_path / "q.csv"
    path.write_text('Invoice Number,Description,Total\nINV-1,"Line one\nline two",5.00\nINV-2,Plain,6.00\n')
    [page] = _pages(path, "csv")
    assert [n for n, _ in page.table.rows] == [1, 2, 3]
    assert page.table.rows[2][1][0] == "INV-2"


def test_empty_csv(tmp_path: Path) -> None:
    path = tmp_path / "e.csv"
    path.write_text("\n  \n")
    with pytest.raises(ProcessingError) as exc:
        _pages(path, "csv")
    assert exc.value.code == ErrorCode.EMPTY_FILE


def test_row_limit(tmp_path: Path) -> None:
    path = tmp_path / "big.csv"
    path.write_text("a,b\n" + "1,2\n" * 50)
    with pytest.raises(ProcessingError) as exc:
        _pages(path, "csv", max_rows=10)
    assert exc.value.code == ErrorCode.TOO_MANY_ROWS


def test_detect_delimiter_fallback() -> None:
    assert detect_delimiter("a;b;c\n1;2;3\n4;5;6\n") == ";"
    assert detect_delimiter("single column\nvalue\n") == ","


@pytest.mark.parametrize(
    "value,expected",
    [(None, ""), (110.0, "110"), (0.1 + 0.2, "0.30000000000000004"), (99.99, "99.99"), (True, "TRUE"), (" x ", "x")],
)
def test_cell_to_str(value: object, expected: str) -> None:
    assert cell_to_str(value) == expected


def test_cell_limit(tmp_path: Path) -> None:
    path = tmp_path / "wide.csv"
    path.write_text(",".join(f"c{i}" for i in range(50)) + "\n" + ",".join("1" * 50) + "\n")
    with pytest.raises(ProcessingError) as exc:
        list(iter_spreadsheet_pages(path, "csv", max_rows=1000, max_cells=60))
    assert exc.value.code == ErrorCode.TOO_MANY_CELLS


def test_malformed_sheet_xml_is_corrupt_not_internal(tmp_path: Path) -> None:
    import zipfile

    wb = Workbook()
    wb.active.append(["Invoice No", "Total"])
    good = tmp_path / "good.xlsx"
    wb.save(good)
    bad = tmp_path / "bad.xlsx"
    with zipfile.ZipFile(good) as src, zipfile.ZipFile(bad, "w") as dst:
        for item in src.infolist():
            data = src.read(item.filename)
            if item.filename == "xl/worksheets/sheet1.xml":
                data = data.replace(b"<sheetData>", b"<sheetData><row r='1'><c r='A1' t='s'><v>oops")
            dst.writestr(item, data)
    with pytest.raises(ProcessingError) as exc:
        _pages(bad, "xlsx")
    assert exc.value.code == ErrorCode.CORRUPT_FILE


def test_formulas_without_saved_values_are_counted(tmp_path: Path) -> None:
    from app.core.config import Settings
    from app.services.extraction.cache import MemoryCache
    from app.services.extraction.service import extract_from_tables

    wb = Workbook()  # openpyxl writes formulas without cached results, like many export scripts
    ws = wb.active
    ws.append(["Invoice No", "Subtotal", "Tax", "Total"])
    ws.append(["INV-1", 100, 10, "=B2+C2"])
    path = tmp_path / "formulas.xlsx"
    wb.save(path)
    [page] = _pages(path, "xlsx")
    assert page.table.details["formulas_without_values"] == 1
    result = extract_from_tables([(1, page.table)], None, MemoryCache(), Settings())
    assert any("formula cell(s)" in r for r in result.outcomes[0].review_reasons)
