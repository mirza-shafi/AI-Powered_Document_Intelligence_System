"""Consistent error response schema and exception handlers.

Clients always receive {"error": {"code", "message", "request_id", "details"?}}.
Internal details (stack traces, SQL, paths) are logged server-side only.
"""

import logging
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.logging import request_id_ctx
from app.schemas.errors import ErrorBody, ErrorResponse

logger = logging.getLogger(__name__)


class AppError(Exception):
    """Domain error with a stable machine-readable code and a client-safe message."""

    def __init__(
        self, code: str, message: str, status_code: int = 400, details: list[dict[str, Any]] | None = None
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code
        self.details = details


def error_response(status: int, code: str, message: str, details: list[dict[str, Any]] | None = None) -> JSONResponse:
    body = ErrorResponse(error=ErrorBody(code=code, message=message, request_id=request_id_ctx.get(), details=details))
    return JSONResponse(status_code=status, content=body.model_dump(exclude_none=True))


async def _app_error(_: Request, exc: AppError) -> JSONResponse:
    return error_response(exc.status_code, exc.code, exc.message, exc.details)


async def _http_error(_: Request, exc: StarletteHTTPException) -> JSONResponse:
    code = {404: "NOT_FOUND", 405: "METHOD_NOT_ALLOWED"}.get(exc.status_code, "HTTP_ERROR")
    message = exc.detail if isinstance(exc.detail, str) else "Request failed"
    return error_response(exc.status_code, code, message)


async def _validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
    # Only location and message: the rejected input value is never echoed back.
    details = [{"loc": [str(p) for p in e.get("loc", ())], "msg": e.get("msg", "")} for e in exc.errors()]
    return error_response(422, "VALIDATION_ERROR", "Request validation failed", details)


def internal_error_response(exc: BaseException) -> JSONResponse:
    """Generic 500; the cause goes to the server log under the request id, never to the client."""
    logger.error("unhandled_error", exc_info=exc, extra={"error_type": type(exc).__name__})
    return error_response(500, "INTERNAL_ERROR", "An unexpected error occurred")


async def _unhandled(_: Request, exc: Exception) -> JSONResponse:
    # Fallback only: the request_context middleware normally turns exceptions into 500s itself.
    return internal_error_response(exc)


def register_exception_handlers(app: FastAPI) -> None:
    app.add_exception_handler(AppError, _app_error)  # type: ignore[arg-type]
    app.add_exception_handler(StarletteHTTPException, _http_error)  # type: ignore[arg-type]
    app.add_exception_handler(RequestValidationError, _validation_error)  # type: ignore[arg-type]
    app.add_exception_handler(Exception, _unhandled)
