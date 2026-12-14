"""Secure upload handling: type detection by magic bytes, extension and MIME checks, size limit,
filename sanitising, SHA-256, and storage under a server-generated path.

The client-supplied filename and MIME type are never trusted: the stored path is generated here and
the stored MIME type comes from content detection.
"""

from __future__ import annotations

import hashlib
import os
import re
import unicodedata
import uuid
import zipfile
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import BinaryIO

from app.services.document_processing.errors import ErrorCode, ProcessingError

CHUNK_SIZE = 1024 * 1024

# Canonical file type -> accepted extensions.
EXTENSIONS: dict[str, tuple[str, ...]] = {
    "pdf": (".pdf",),
    "jpg": (".jpg", ".jpeg"),
    "png": (".png",),
    "tiff": (".tif", ".tiff"),
    "xlsx": (".xlsx",),
    "xls": (".xls",),
    "csv": (".csv",),
}
EXTENSION_TO_TYPE = {ext: ftype for ftype, exts in EXTENSIONS.items() for ext in exts}

# MIME type stored for each detected type (from content, not from the client).
CANONICAL_MIME = {
    "pdf": "application/pdf",
    "jpg": "image/jpeg",
    "png": "image/png",
    "tiff": "image/tiff",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "xls": "application/vnd.ms-excel",
    "csv": "text/csv",
}

# MIME types a browser or client may legitimately declare for each type. Browsers vary, notably for CSV
# (Windows reports application/vnd.ms-excel) and often fall back to application/octet-stream.
GENERIC_MIMES = {"", "application/octet-stream", "binary/octet-stream"}
ACCEPTED_DECLARED_MIMES: dict[str, set[str]] = {
    "pdf": {"application/pdf", "application/x-pdf"},
    "jpg": {"image/jpeg", "image/pjpeg", "image/jpg"},
    "png": {"image/png", "image/x-png"},
    "tiff": {"image/tiff", "image/x-tiff"},
    "xlsx": {CANONICAL_MIME["xlsx"], "application/zip", "application/x-zip-compressed"},
    "xls": {"application/vnd.ms-excel", "application/msexcel", "application/x-msexcel", "application/x-excel"},
    "csv": {
        "text/csv",
        "text/plain",
        "application/csv",
        "text/x-csv",
        "application/vnd.ms-excel",
        "text/comma-separated-values",
    },
}

OLE2_MAGIC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
# Directory entry names inside an OLE2 container are UTF-16LE. "EncryptionInfo" marks an
# encrypted OOXML package (password-protected .xlsx).
OLE_ENCRYPTION_INFO = "EncryptionInfo".encode("utf-16-le")

_UNSAFE_FILENAME_CHARS = re.compile(r"[^\w.\- ()]+", re.UNICODE)
_MAX_FILENAME_LEN = 200


@dataclass(frozen=True, slots=True)
class StoredFile:
    file_type: str
    mime_type: str
    original_filename: str  # sanitised display name, never used to build a path
    stored_path: str  # relative to the upload dir
    size_bytes: int
    sha256: str


def sanitize_filename(name: str | None) -> str:
    """Return a display-safe filename: no directories, control characters or odd Unicode forms."""
    name = unicodedata.normalize("NFKC", name or "")
    name = name.replace("\\", "/").split("/")[-1]  # drop any client-side path
    name = "".join(ch for ch in name if unicodedata.category(ch)[0] != "C")  # control/format chars
    name = _UNSAFE_FILENAME_CHARS.sub("_", name).strip(" .")
    if not name:
        return "upload"
    if len(name) > _MAX_FILENAME_LEN:
        stem, dot, ext = name.rpartition(".")
        ext = ext[:16] if dot else ""
        name = (stem if dot else name)[: _MAX_FILENAME_LEN - len(ext) - 1] + (f".{ext}" if ext else "")
    return name


def _looks_like_text(sample: bytes) -> bool:
    if not sample:
        return False
    if b"\x00" in sample and not (sample.startswith((b"\xff\xfe", b"\xfe\xff"))):
        return False  # NUL bytes only make sense in UTF-16 with a BOM
    return True


def detect_type(header: bytes) -> str | None:
    """Detect file type from leading bytes. Returns a canonical type, 'zip', 'ole2', 'text' or None."""
    if header.startswith(b"%PDF-"):
        return "pdf"
    if header.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if header.startswith(b"\xff\xd8\xff"):
        return "jpg"
    if header.startswith((b"II*\x00", b"MM\x00*")):
        return "tiff"
    if header.startswith(b"PK\x03\x04"):
        return "zip"
    if header.startswith(OLE2_MAGIC):
        return "ole2"
    if _looks_like_text(header):
        return "text"
    return None


def _check_xlsx_package(path: Path, max_uncompressed: int) -> None:
    try:
        with zipfile.ZipFile(path) as zf:
            names = set(zf.namelist())
            if "xl/workbook.xml" not in names or "[Content_Types].xml" not in names:
                raise ProcessingError(ErrorCode.UNSUPPORTED_FILE_TYPE, "ZIP archive is not an Excel workbook (.xlsx)")
            if sum(info.file_size for info in zf.infolist()) > max_uncompressed:
                raise ProcessingError(ErrorCode.FILE_TOO_LARGE, "Workbook expands beyond the allowed size")
    except zipfile.BadZipFile as exc:
        raise ProcessingError(ErrorCode.CORRUPT_FILE, "Workbook archive is corrupt or truncated") from exc


def ole_is_encrypted(path: Path) -> bool:
    """True if an OLE2 container holds an EncryptionInfo stream (password-protected OOXML)."""
    overlap = len(OLE_ENCRYPTION_INFO)
    tail = b""
    with path.open("rb") as fh:
        while chunk := fh.read(CHUNK_SIZE):
            if OLE_ENCRYPTION_INFO in tail + chunk:
                return True
            tail = chunk[-overlap:]
    return False


def resolve_file_type(path: Path, extension_type: str, max_zip_uncompressed: int) -> str:
    """Confirm the content matches the claimed extension type. Returns the canonical type."""
    with path.open("rb") as fh:
        header = fh.read(8192)
    detected = detect_type(header)

    if extension_type == "xlsx":
        if detected == "ole2" and ole_is_encrypted(path):
            raise ProcessingError(ErrorCode.PASSWORD_PROTECTED, "Workbook is password-protected")
        if detected != "zip":
            raise ProcessingError(ErrorCode.EXTENSION_MISMATCH, "File content is not an .xlsx workbook")
        _check_xlsx_package(path, max_zip_uncompressed)
        return "xlsx"
    if extension_type == "xls":
        if detected != "ole2":
            raise ProcessingError(ErrorCode.EXTENSION_MISMATCH, "File content is not an .xls workbook")
        if ole_is_encrypted(path):
            raise ProcessingError(ErrorCode.PASSWORD_PROTECTED, "Workbook is password-protected")
        return "xls"
    if extension_type == "csv":
        if detected != "text":
            raise ProcessingError(ErrorCode.EXTENSION_MISMATCH, "File content is not plain-text CSV")
        return "csv"
    if detected != extension_type:
        if detected is None:
            raise ProcessingError(ErrorCode.UNSUPPORTED_FILE_TYPE, "File content type is not supported")
        raise ProcessingError(
            ErrorCode.EXTENSION_MISMATCH, f"File content does not match the .{extension_type} extension"
        )
    return extension_type


def _extension_type(filename: str) -> str:
    ext = os.path.splitext(filename)[1].lower()
    ftype = EXTENSION_TO_TYPE.get(ext)
    if ftype is None:
        allowed = ", ".join(sorted(EXTENSION_TO_TYPE))
        raise ProcessingError(ErrorCode.UNSUPPORTED_FILE_TYPE, f"Unsupported file extension; allowed: {allowed}")
    return ftype


def _check_declared_mime(declared: str | None, file_type: str) -> None:
    mime = (declared or "").split(";")[0].strip().lower()
    if mime in GENERIC_MIMES:
        return
    if mime not in ACCEPTED_DECLARED_MIMES[file_type]:
        raise ProcessingError(ErrorCode.MIME_MISMATCH, f"Declared content type does not match a .{file_type} file")


def store_upload(
    stream: BinaryIO | Iterable[bytes],
    original_filename: str | None,
    declared_mime: str | None,
    upload_dir: str | Path,
    max_bytes: int,
    max_zip_uncompressed_bytes: int = 500 * 1024 * 1024,
) -> StoredFile:
    """Validate and store one upload. Streams to disk in chunks; never holds the whole file in memory.

    On any validation failure the partial file is removed and ProcessingError is raised.
    """
    display_name = sanitize_filename(original_filename)
    file_type = _extension_type(display_name)
    _check_declared_mime(declared_mime, file_type)

    root = Path(upload_dir).resolve()
    now = datetime.now(UTC)
    rel_dir = Path(f"{now:%Y}") / f"{now:%m}"
    target_dir = root / rel_dir
    target_dir.mkdir(parents=True, exist_ok=True)
    stored_name = f"{uuid.uuid4().hex}.{EXTENSIONS[file_type][0].lstrip('.')}"
    final_path = target_dir / stored_name
    tmp_path = target_dir / f".{stored_name}.part"

    digest = hashlib.sha256()
    size = 0
    chunks = iter(lambda: stream.read(CHUNK_SIZE), b"") if hasattr(stream, "read") else iter(stream)
    try:
        # O_EXCL: never follow or overwrite an existing path. 0o640: not world-readable.
        fd = os.open(tmp_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o640)
        with os.fdopen(fd, "wb") as out:
            for chunk in chunks:
                size += len(chunk)
                if size > max_bytes:
                    raise ProcessingError(
                        ErrorCode.FILE_TOO_LARGE, f"File exceeds the {max_bytes // (1024 * 1024)} MB limit"
                    )
                digest.update(chunk)
                out.write(chunk)
        if size == 0:
            raise ProcessingError(ErrorCode.EMPTY_FILE, "File is empty")
        resolve_file_type(tmp_path, file_type, max_zip_uncompressed_bytes)
        os.replace(tmp_path, final_path)
    except BaseException:
        tmp_path.unlink(missing_ok=True)
        raise

    return StoredFile(
        file_type=file_type,
        mime_type=CANONICAL_MIME[file_type],
        original_filename=display_name,
        stored_path=str(rel_dir / stored_name),
        size_bytes=size,
        sha256=digest.hexdigest(),
    )


def resolve_stored_path(upload_dir: str | Path, stored_path: str) -> Path:
    """Map a stored relative path back to disk, refusing anything that escapes the upload dir."""
    root = Path(upload_dir).resolve()
    full = (root / stored_path).resolve()
    if not full.is_relative_to(root):
        raise ProcessingError(ErrorCode.UNSUPPORTED_FILE_TYPE, "Invalid stored path")
    return full
