"""FastAPI application factory."""

import logging
import re
import time
import uuid

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware

from app.api.router import api_router
from app.core.config import Settings, get_settings
from app.core.errors import register_exception_handlers
from app.core.logging import configure_logging, request_id_ctx

logger = logging.getLogger("app.request")

# Accept a caller-supplied request id only if it is short and safe to log.
_SAFE_REQUEST_ID = re.compile(r"^[A-Za-z0-9._-]{8,64}$")
_DOCS_PATHS = ("/docs", "/redoc", "/openapi.json")


def _error_response(status: int, code: str, message: str) -> Response:
    from fastapi.responses import JSONResponse

    body = {"error": {"code": code, "message": message, "request_id": request_id_ctx.get()}}
    return JSONResponse(status_code=status, content={"error": {k: v for k, v in body["error"].items() if v}})


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.log_level)

    app = FastAPI(
        title="Document Intelligence API",
        version="0.1.0",
        description="Invoice document processing, extraction, validation and search.",
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=False,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Content-Type", "X-Request-ID"],
        expose_headers=["X-Request-ID"],
    )

    upload_limit = settings.max_upload_bytes * settings.max_files_per_upload + 1024 * 1024  # + multipart overhead

    @app.middleware("http")
    async def upload_size_guard(request: Request, call_next) -> Response:  # type: ignore[no-untyped-def]
        """Reject oversized uploads before the multipart body is spooled to disk."""
        if request.method == "POST" and request.url.path.rstrip("/") == "/api/v1/documents":
            length = request.headers.get("content-length")
            if length is None:
                return _error_response(411, "LENGTH_REQUIRED", "Content-Length header is required for uploads")
            if not length.isdigit() or int(length) > upload_limit:
                return _error_response(413, "PAYLOAD_TOO_LARGE", "Upload exceeds the allowed total size")
        return await call_next(request)

    @app.middleware("http")
    async def request_context(request: Request, call_next) -> Response:  # type: ignore[no-untyped-def]
        incoming = request.headers.get("x-request-id", "")
        rid = incoming if _SAFE_REQUEST_ID.match(incoming) else uuid.uuid4().hex
        token = request_id_ctx.set(rid)
        start = time.perf_counter()
        status = 500
        try:
            response = await call_next(request)
            status = response.status_code
        finally:
            logger.info(
                "request",
                extra={
                    "method": request.method,
                    "path": request.url.path,  # path only; query strings may carry user data
                    "status": status,
                    "duration_ms": round((time.perf_counter() - start) * 1000, 1),
                },
            )
            request_id_ctx.reset(token)
        response.headers["X-Request-ID"] = rid
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        # A route that sets its own CSP (the file preview, framed by the frontend) keeps it.
        if "content-security-policy" not in response.headers:
            response.headers["X-Frame-Options"] = "DENY"
            if not request.url.path.startswith(_DOCS_PATHS):
                # JSON API: nothing to load or frame. Swagger UI needs its CDN assets, so it is exempt.
                response.headers["Content-Security-Policy"] = "default-src 'none'; frame-ancestors 'none'"
        return response

    register_exception_handlers(app)
    app.include_router(api_router)
    return app


app = create_app()
