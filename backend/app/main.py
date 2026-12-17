"""FastAPI application factory."""

import logging
import re
import threading
import time
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware

from app.api.router import api_router
from app.core.config import Settings, get_settings
from app.core.errors import error_response, internal_error_response, register_exception_handlers
from app.core.logging import configure_logging, request_id_ctx
from app.services.search.embedder import get_embedder

logger = logging.getLogger("app.request")

# Accept a caller-supplied request id only if it is short and safe to log.
_SAFE_REQUEST_ID = re.compile(r"^[A-Za-z0-9._-]{8,64}$")
_DOCS_PATHS = ("/docs", "/redoc", "/openapi.json")


def _warm_embedder(settings: Settings) -> None:
    """Load the embedding model once so the first semantic search does not pay the load time.
    Failures are logged and left to the search endpoint, which reports them per request."""
    try:
        start = time.perf_counter()
        get_embedder(settings.embedding_model, settings.embedding_batch_size).encode(["warm-up"])
        logger.info("embedder_ready", extra={"duration_ms": round((time.perf_counter() - start) * 1000, 1)})
    except Exception as exc:  # startup must not fail because the model is unavailable
        logger.warning("embedder_warmup_failed", extra={"error_type": type(exc).__name__})


def start_embedder_warmup(settings: Settings) -> threading.Thread | None:
    if not (settings.embeddings_enabled and settings.embedding_warmup):
        return None
    thread = threading.Thread(target=_warm_embedder, args=(settings,), name="embedder-warmup", daemon=True)
    thread.start()
    return thread


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.log_level)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        # A daemon thread: startup and /health are not blocked while the model loads.
        start_embedder_warmup(settings)
        yield

    app = FastAPI(
        title="Document Intelligence API",
        version="0.1.0",
        description="Invoice document processing, extraction, validation and search.",
        lifespan=lifespan,
    )

    # Middleware runs outermost-last-added: CORS -> request_context -> upload_size_guard -> routes.
    # CORS is outermost so every response, including 411/413 and 500, carries the CORS headers and the
    # browser can read the error body instead of reporting an opaque network failure.

    upload_limit = settings.max_upload_bytes * settings.max_files_per_upload + 1024 * 1024  # + multipart overhead

    @app.middleware("http")
    async def upload_size_guard(request: Request, call_next) -> Response:  # type: ignore[no-untyped-def]
        """Reject oversized uploads before the multipart body is spooled to disk."""
        if request.method == "POST" and request.url.path.rstrip("/") == "/api/v1/documents":
            length = request.headers.get("content-length")
            if length is None:
                return error_response(411, "LENGTH_REQUIRED", "Content-Length header is required for uploads")
            if not length.isdigit() or int(length) > upload_limit:
                return error_response(413, "PAYLOAD_TOO_LARGE", "Upload exceeds the allowed total size")
        return await call_next(request)

    @app.middleware("http")
    async def request_context(request: Request, call_next) -> Response:  # type: ignore[no-untyped-def]
        incoming = request.headers.get("x-request-id", "")
        rid = incoming if _SAFE_REQUEST_ID.match(incoming) else uuid.uuid4().hex
        token = request_id_ctx.set(rid)
        start = time.perf_counter()
        status = 500
        try:
            try:
                response = await call_next(request)
            except Exception as exc:
                # Built here, inside the request context, so the 500 keeps its request_id and the
                # security headers below (Starlette's outer error handler would run after the reset).
                response = internal_error_response(exc)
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

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=False,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Content-Type", "X-Request-ID"],
        expose_headers=["X-Request-ID"],
    )

    register_exception_handlers(app)
    app.include_router(api_router)
    return app


app = create_app()
