import hashlib
import io
import os
import zipfile
from pathlib import Path

import pytest
from openpyxl import Workbook

from app.services.document_processing.errors import ErrorCode, ProcessingError
from app.services.document_processing.file_validation import (
    detect_type,
    resolve_stored_path,
    sanitize_filename,
    store_upload,
)

pytestmark = pytest.mark.unit
MB = 1024 * 1024
PDF = b"%PDF-1.7\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32


def _store(tmp_path: Path, data: bytes, name: str, mime: str | None = None, max_bytes: int = MB):
    return store_upload(io.BytesIO(data), name, mime, tmp_path / "uploads", max_bytes)


def _code(exc_info) -> ErrorCode:
    return exc_info.value.code


def _xlsx_bytes() -> bytes:
    wb = Workbook()
    wb.active["A1"] = "Invoice Number"
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


@pytest.mark.parametrize(
    "header,expected",
    [
        (b"%PDF-1.4", "pdf"),
        (b"\x89PNG\r\n\x1a\nxxxx", "png"),
        (b"\xff\xd8\xff\xe0", "jpg"),
        (b"II*\x00", "tiff"),
        (b"MM\x00*", "tiff"),
        (b"PK\x03\x04", "zip"),
        (b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1", "ole2"),
        (b"a,b,c\n1,2,3\n", "text"),
        (b"\x00\x01\x02binary", None),
    ],
)
def test_detect_type_by_magic_bytes(header: bytes, expected: str | None) -> None:
    assert detect_type(header) == expected


def test_stores_pdf_under_generated_path_with_sha256(tmp_path: Path) -> None:
    stored = _store(tmp_path, PDF, "../../etc/passwd/My Invoice.pdf", "application/pdf")
    assert stored.file_type == "pdf" and stored.mime_type == "application/pdf"
    assert stored.original_filename == "My Invoice.pdf"
    assert stored.sha256 == hashlib.sha256(PDF).hexdigest()
    assert stored.size_bytes == len(PDF)
    full = resolve_stored_path(tmp_path / "uploads", stored.stored_path)
    assert full.read_bytes() == PDF
    assert "My Invoice" not in stored.stored_path  # client name never used for the path
    assert oct(full.stat().st_mode & 0o777) == "0o640"
    assert not list(full.parent.glob(".*.part"))


def test_xlsx_accepted_and_checked_as_workbook(tmp_path: Path) -> None:
    stored = _store(tmp_path, _xlsx_bytes(), "book.xlsx", "application/octet-stream")
    assert stored.file_type == "xlsx"


def test_csv_accepted_with_windows_mime(tmp_path: Path) -> None:
    stored = _store(tmp_path, b"Invoice Number,Total\nINV-1,10.00\n", "data.csv", "application/vnd.ms-excel")
    assert stored.file_type == "csv" and stored.mime_type == "text/csv"


@pytest.mark.parametrize(
    "data,name,mime,code",
    [
        (b"", "empty.pdf", "application/pdf", ErrorCode.EMPTY_FILE),
        (PDF, "invoice.exe", "application/pdf", ErrorCode.UNSUPPORTED_FILE_TYPE),
        (PDF, "invoice", None, ErrorCode.UNSUPPORTED_FILE_TYPE),
        (PNG, "invoice.pdf", "application/pdf", ErrorCode.EXTENSION_MISMATCH),
        (PDF, "invoice.pdf", "image/png", ErrorCode.MIME_MISMATCH),
        (b"\x00\x01\x02\x03binary", "data.csv", "text/csv", ErrorCode.EXTENSION_MISMATCH),
        (b"PK\x03\x04garbage", "book.xlsx", None, ErrorCode.CORRUPT_FILE),
        (PDF, "book.xlsx", None, ErrorCode.EXTENSION_MISMATCH),
        (b"\x89PNG\r\n\x1a\n", "scan.jpg", "image/jpeg", ErrorCode.EXTENSION_MISMATCH),
    ],
)
def test_rejections_have_specific_codes(tmp_path: Path, data: bytes, name: str, mime: str | None, code) -> None:
    with pytest.raises(ProcessingError) as exc:
        _store(tmp_path, data, name, mime)
    assert _code(exc) == code
    assert not [p for p in (tmp_path / "uploads").rglob("*") if p.is_file()]  # partial file removed


def test_size_limit_is_enforced_while_streaming(tmp_path: Path) -> None:
    with pytest.raises(ProcessingError) as exc:
        _store(tmp_path, PDF + b"0" * 2048, "big.pdf", "application/pdf", max_bytes=1024)
    assert _code(exc) == ErrorCode.FILE_TOO_LARGE


def test_zip_that_is_not_a_workbook(tmp_path: Path) -> None:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("readme.txt", "hello")
    with pytest.raises(ProcessingError) as exc:
        _store(tmp_path, buf.getvalue(), "book.xlsx")
    assert _code(exc) == ErrorCode.UNSUPPORTED_FILE_TYPE


def test_zip_bomb_guard(tmp_path: Path) -> None:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", "<x/>")
        zf.writestr("xl/workbook.xml", "<x/>")
        zf.writestr("xl/big.xml", "0" * (3 * MB))  # compresses to a few KB
    with pytest.raises(ProcessingError) as exc:
        store_upload(io.BytesIO(buf.getvalue()), "book.xlsx", None, tmp_path, MB, max_zip_uncompressed_bytes=MB)
    assert _code(exc) == ErrorCode.FILE_TOO_LARGE


def test_password_protected_xlsx_detected(tmp_path: Path) -> None:
    import msoffcrypto.format.ooxml as ooxml

    plain = io.BytesIO(_xlsx_bytes())
    encrypted = io.BytesIO()
    ooxml.OOXMLFile(plain).encrypt("synthetic-pass", encrypted)
    with pytest.raises(ProcessingError) as exc:
        _store(tmp_path, encrypted.getvalue(), "locked.xlsx")
    assert _code(exc) == ErrorCode.PASSWORD_PROTECTED


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("invoice.pdf", "invoice.pdf"),
        ("C:\\Users\\x\\scan 01.PNG", "scan 01.PNG"),
        ("../../../etc/passwd", "passwd"),
        ("bad\x00name\r\n.csv", "badname.csv"),
        ("  ...  ", "upload"),
        ("<script>.pdf", "_script_.pdf"),
        ("x" * 300 + ".pdf", "x" * 196 + ".pdf"),
    ],
)
def test_sanitize_filename(raw: str, expected: str) -> None:
    assert sanitize_filename(raw) == expected


def test_resolve_stored_path_refuses_escape(tmp_path: Path) -> None:
    with pytest.raises(ProcessingError):
        resolve_stored_path(tmp_path, "../outside.pdf")
    with pytest.raises(ProcessingError):
        resolve_stored_path(tmp_path, os.path.abspath("/etc/passwd"))
