"""Import every model so Base.metadata is complete for Alembic."""

from app.models.base import Base
from app.models.document import Document, DocumentPage
from app.models.invoice import CorrectionHistory, Invoice, InvoiceLineItem, ValidationError
from app.models.processing import ProcessingHistory, ProcessingJob
from app.models.search import DocumentEmbedding
from app.models.verification import VerificationResult, VerificationRun

__all__ = [
    "Base",
    "CorrectionHistory",
    "Document",
    "DocumentEmbedding",
    "DocumentPage",
    "Invoice",
    "InvoiceLineItem",
    "ProcessingHistory",
    "ProcessingJob",
    "ValidationError",
    "VerificationResult",
    "VerificationRun",
]
