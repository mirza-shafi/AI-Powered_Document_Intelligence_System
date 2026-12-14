"""Top-level router."""

from fastapi import APIRouter

from app.api.routes import documents, health, invoices, jobs, search, verifications
from app.schemas.errors import ErrorResponse

# Every route documents the shared error body, so clients get one generated error type.
api_router = APIRouter(responses={500: {"model": ErrorResponse, "description": "Internal error"}})
api_router.include_router(health.router)
api_router.include_router(documents.router)
api_router.include_router(invoices.router)
api_router.include_router(jobs.router)
api_router.include_router(search.router)
api_router.include_router(verifications.router)
