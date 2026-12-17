"""Stable error codes for document processing. Codes are part of the API contract; messages are safe to show."""

from enum import StrEnum


class ErrorCode(StrEnum):
    EMPTY_FILE = "EMPTY_FILE"
    FILE_TOO_LARGE = "FILE_TOO_LARGE"
    UNSUPPORTED_FILE_TYPE = "UNSUPPORTED_FILE_TYPE"
    EXTENSION_MISMATCH = "EXTENSION_MISMATCH"
    MIME_MISMATCH = "MIME_MISMATCH"
    CORRUPT_FILE = "CORRUPT_FILE"
    PASSWORD_PROTECTED = "PASSWORD_PROTECTED"
    TOO_MANY_PAGES = "TOO_MANY_PAGES"
    IMAGE_TOO_LARGE = "IMAGE_TOO_LARGE"
    ENCODING_UNDETECTED = "ENCODING_UNDETECTED"
    TOO_MANY_ROWS = "TOO_MANY_ROWS"
    TOO_MANY_CELLS = "TOO_MANY_CELLS"
    OCR_FAILED = "OCR_FAILED"
    PAGE_FAILED = "PAGE_FAILED"


class ProcessingError(Exception):
    """A document-level failure with a specific code. Never wraps a stack trace into the message."""

    def __init__(self, code: ErrorCode, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message

    def __repr__(self) -> str:
        return f"ProcessingError({self.code.value}, {self.message!r})"
