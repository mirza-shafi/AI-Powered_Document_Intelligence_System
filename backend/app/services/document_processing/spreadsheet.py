"""XLSX / XLS / CSV parsing. Every sheet becomes one page; sheet name and 1-based row numbers are kept.

Readers stream rows (openpyxl read-only mode, xlrd on-demand sheets, csv module over a text stream)
instead of loading whole workbooks into DataFrames, so row numbers stay exact and memory stays bounded.
"""

from __future__ import annotations

import csv
import datetime as dt
import logging
import time
import zipfile
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path

from charset_normalizer import from_bytes

from app.services.document_processing.errors import ErrorCode, ProcessingError
from app.services.document_processing.types import PageResult

log = logging.getLogger(__name__)

CSV_SAMPLE_BYTES = 256 * 1024
CSV_DELIMITERS = ",;\t|"


@dataclass(slots=True)
class SheetTable:
    name: str
    rows: list[tuple[int, list[str]]] = field(default_factory=list)  # (row_number, cell values); non-empty rows only
    # (row_number, column index) of cells stored as numbers in the workbook. Their text is an exact
    # decimal ("2.125"), so readers must not apply thousands-separator guessing to it.
    numeric: set[tuple[int, int]] = field(default_factory=set)
    details: dict = field(default_factory=dict)


def cell_to_str(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, dt.datetime):
        return value.date().isoformat() if value.time() == dt.time() else value.isoformat()
    if isinstance(value, dt.date):
        return value.isoformat()
    if isinstance(value, float):
        if value.is_integer():
            return str(int(value))
        return str(Decimal(repr(value)))  # shortest round-trip repr, no binary float noise
    return str(value).strip()


def render_table_text(table: SheetTable) -> str:
    """Text form used for full-text search and embeddings: one line per row with its row number."""
    return "\n".join(f"Row {n}: " + " | ".join(c for c in cells) for n, cells in table.rows)


DEFAULT_MAX_CELLS = 5_000_000


class _RowBudget:
    """Rows and non-empty-row cells across all sheets of one file."""

    def __init__(self, limit: int, cell_limit: int = DEFAULT_MAX_CELLS) -> None:
        self.limit, self.used = limit, 0
        self.cell_limit, self.cells = cell_limit, 0

    def take(self, cells: int = 0) -> None:
        self.used += 1
        self.cells += cells
        if self.used > self.limit:
            raise ProcessingError(ErrorCode.TOO_MANY_ROWS, f"Spreadsheet has more than {self.limit} rows")
        if self.cells > self.cell_limit:
            raise ProcessingError(ErrorCode.TOO_MANY_CELLS, f"Spreadsheet has more than {self.cell_limit} cells")


def _collect(name: str, rows: Iterable[tuple[int, Iterable[object]]], budget: _RowBudget) -> SheetTable:
    table = SheetTable(name=name)
    for number, raw in rows:
        values = list(raw)
        cells = [cell_to_str(v) for v in values]
        while cells and cells[-1] == "":
            cells.pop()
        if any(cells):
            budget.take(len(cells))
            table.rows.append((number, cells))
            table.numeric.update(
                (number, i)
                for i, v in enumerate(values[: len(cells)])
                if isinstance(v, int | float | Decimal) and not isinstance(v, bool)
            )
    return table


def _is_formula(value: object) -> bool:
    return (isinstance(value, str) and value.startswith("=")) or type(value).__name__ in (
        "ArrayFormula",
        "DataTableFormula",
    )


def read_xlsx(path: Path, max_rows: int, max_cells: int = DEFAULT_MAX_CELLS) -> Iterator[SheetTable]:
    from openpyxl import load_workbook
    from openpyxl.utils.exceptions import InvalidFileException

    try:
        wb = load_workbook(path, read_only=True, data_only=True)
        # Second read-only pass over the same rows to see formulas: a formula whose result was never saved
        # (files written by scripts, not Excel) reads as an empty cell with data_only=True.
        formulas_wb = load_workbook(path, read_only=True, data_only=False)
    except (zipfile.BadZipFile, InvalidFileException, KeyError, OSError, ValueError) as exc:
        raise ProcessingError(ErrorCode.CORRUPT_FILE, "Workbook is corrupt or unreadable") from exc
    except Exception as exc:  # malformed XML and other parser failures inside openpyxl
        log.warning("workbook could not be opened", extra={"error_type": type(exc).__name__})
        raise ProcessingError(ErrorCode.CORRUPT_FILE, "Workbook is corrupt or unreadable") from exc
    budget = _RowBudget(max_rows, max_cells)
    try:
        for ws, ws_formulas in zip(wb.worksheets, formulas_wb.worksheets, strict=True):
            missing = 0

            def rows(ws=ws, ws_formulas=ws_formulas):
                nonlocal missing
                # min_row=1 makes openpyxl yield leading and in-between empty rows, so numbers match the sheet.
                # Same file, same rows; strict=False so a reader quirk cannot turn into a crash here.
                pairs = zip(
                    ws.iter_rows(min_row=1, values_only=True),
                    ws_formulas.iter_rows(min_row=1, values_only=True),
                    strict=False,
                )
                for number, (values, raw) in enumerate(pairs, start=1):
                    missing += sum(1 for v, f in zip(values, raw, strict=False) if v is None and _is_formula(f))
                    yield number, values

            try:
                table = _collect(ws.title, rows(), budget)
            except ProcessingError:
                raise
            except Exception as exc:  # bad XML, bad zip member, unexpected cell types
                log.warning("workbook sheet could not be read", extra={"error_type": type(exc).__name__})
                raise ProcessingError(ErrorCode.CORRUPT_FILE, "Workbook sheet is corrupt") from exc
            if missing:
                table.details["formulas_without_values"] = missing
            yield table
    finally:
        wb.close()
        formulas_wb.close()


def read_xls(path: Path, max_rows: int, max_cells: int = DEFAULT_MAX_CELLS) -> Iterator[SheetTable]:
    import xlrd
    import xlrd.compdoc

    try:
        book = xlrd.open_workbook(path, on_demand=True)
    except xlrd.XLRDError as exc:
        if "encrypt" in str(exc).lower():
            raise ProcessingError(ErrorCode.PASSWORD_PROTECTED, "Workbook is password-protected") from exc
        raise ProcessingError(ErrorCode.CORRUPT_FILE, "Workbook is corrupt or unreadable") from exc
    except (xlrd.compdoc.CompDocError, OSError, ValueError, AssertionError, IndexError, KeyError) as exc:
        raise ProcessingError(ErrorCode.CORRUPT_FILE, "Workbook is corrupt or unreadable") from exc
    budget = _RowBudget(max_rows, max_cells)
    try:
        for index in range(book.nsheets):
            sheet = book.sheet_by_index(index)

            def values(sheet=sheet):
                for r in range(sheet.nrows):
                    out = []
                    for cell in sheet.row(r):
                        if cell.ctype == xlrd.XL_CELL_DATE:
                            out.append(xlrd.xldate_as_datetime(cell.value, book.datemode))
                        else:
                            out.append(cell.value)
                    yield r + 1, out

            yield _collect(sheet.name, values(), budget)
            book.unload_sheet(index)
    finally:
        book.release_resources()


def detect_encoding(sample: bytes) -> str:
    if sample.startswith(b"\xef\xbb\xbf"):
        return "utf-8-sig"
    if sample.startswith((b"\xff\xfe", b"\xfe\xff")):
        return "utf-16"
    try:
        sample.decode("utf-8")
        return "utf-8"
    except UnicodeDecodeError as exc:
        # A multi-byte character cut by the sample boundary is still valid UTF-8.
        if exc.start >= len(sample) - 3:
            return "utf-8"
    best = from_bytes(sample).best()
    if best is None:
        raise ProcessingError(ErrorCode.ENCODING_UNDETECTED, "Could not detect the CSV text encoding")
    return best.encoding


def detect_delimiter(text_sample: str) -> str:
    try:
        return csv.Sniffer().sniff(text_sample, delimiters=CSV_DELIMITERS).delimiter
    except csv.Error:
        lines = [ln for ln in text_sample.splitlines()[:20] if ln.strip()]
        counts = {d: [ln.count(d) for ln in lines] for d in CSV_DELIMITERS}
        # Prefer a delimiter that appears the same non-zero number of times on every line.
        consistent = [d for d, c in counts.items() if c and min(c) > 0 and len(set(c)) == 1]
        if consistent:
            return max(consistent, key=lambda d: counts[d][0])
        return ","


def read_csv(path: Path, max_rows: int, max_cells: int = DEFAULT_MAX_CELLS) -> Iterator[SheetTable]:
    with path.open("rb") as fh:
        sample = fh.read(CSV_SAMPLE_BYTES)
    if not sample.strip():
        raise ProcessingError(ErrorCode.EMPTY_FILE, "CSV file is empty")
    encoding = detect_encoding(sample)
    try:
        text_sample = sample.decode(encoding, errors="ignore")
        delimiter = detect_delimiter(text_sample)
        budget = _RowBudget(max_rows, max_cells)
        with path.open("r", encoding=encoding, newline="", errors="strict") as fh:
            reader = csv.reader(fh, delimiter=delimiter)
            table = _collect(path.stem, ((i, row) for i, row in enumerate(reader, start=1)), budget)
    except UnicodeDecodeError as exc:
        raise ProcessingError(
            ErrorCode.ENCODING_UNDETECTED, "CSV contains bytes invalid for its detected encoding"
        ) from exc
    except csv.Error as exc:
        raise ProcessingError(ErrorCode.CORRUPT_FILE, "CSV is malformed") from exc
    if not table.rows:
        raise ProcessingError(ErrorCode.EMPTY_FILE, "CSV file has no data rows")
    table.name = "csv"
    table.details.update(encoding=encoding, delimiter=delimiter)
    yield table


def iter_spreadsheet_pages(
    path: Path, file_type: str, *, max_rows: int, max_cells: int = DEFAULT_MAX_CELLS
) -> Iterator[PageResult]:
    readers = {"xlsx": read_xlsx, "xls": read_xls, "csv": read_csv}
    started = time.perf_counter()
    for index, table in enumerate(readers[file_type](path, max_rows, max_cells)):
        result = PageResult(
            page_number=index + 1,
            method="spreadsheet",
            sheet_name=table.name,
            text=render_table_text(table),
            table=table,
        )
        result.details.update(table.details, rows=len(table.rows))
        result.duration_ms = int((time.perf_counter() - started) * 1000)
        started = time.perf_counter()
        yield result
