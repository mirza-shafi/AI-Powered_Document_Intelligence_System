"""Top-level router. Feature routers (documents, invoices, search, ...) are added in later phases."""

from fastapi import APIRouter

from app.api.routes import health
from app.schemas.errors import ErrorResponse

# Every route documents the shared error body, so clients get one generated error type.
api_router = APIRouter(responses={500: {"model": ErrorResponse, "description": "Internal error"}})
api_router.include_router(health.router)
