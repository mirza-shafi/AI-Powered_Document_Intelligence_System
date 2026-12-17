"""Document endpoints: upload, list, detail, status, pages, invoices, validation errors, history, file, reprocess."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, File, Query, UploadFile, status
from fastapi.responses import FileResponse

from app.api.deps import DbDep, DispatcherDep, PageDep, SettingsDep
from app.core.errors import AppError
from app.models import Document
from app.repositories import documents as doc_repo
from app.repositories import invoices as inv_repo
from app.schemas.common import Page
from app.schemas.documents import (
    DocumentDetail,
    DocumentStatus,
    DocumentStatusOut,
    DocumentSummary,
    FileType,
    HistoryEvent,
    JobOut,
    PageSummary,
    PageText,
    UploadError,
    UploadItem,
    UploadResponse,
)
from app.schemas.errors import ErrorResponse
from app.schemas.invoices import InvoiceOut, LineItemOut, ValidationErrorOut
from app.services import jobs
from app.services.document_processing.errors import ProcessingError
from app.services.document_processing.file_validation import resolve_stored_path, sanitize_filename, store_upload

router = APIRouter(prefix="/api/v1/documents", tags=["documents"])
NOT_FOUND = {404: {"model": ErrorResponse, "description": "Document not found"}}


def _get(db, document_id: uuid.UUID, *, lock: bool = False) -> Document:
    document = db.get(Document, document_id, with_for_update=lock)
    if document is None:
        raise AppError("NOT_FOUND", "Document not found", 404)
    return document


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    response_model=UploadResponse,
    responses={400: {"model": ErrorResponse, "description": "No file accepted"}, 413: {"model": ErrorResponse}},
    summary="Upload one or more documents and queue them for processing",
)
def upload_documents(
    files: Annotated[list[UploadFile], File(description="PDF, JPG, PNG, TIFF, XLSX, XLS or CSV files")],
    db: DbDep,
    settings: SettingsDep,
    dispatcher: DispatcherDep,
) -> UploadResponse:
    if len(files) > settings.max_files_per_upload:
        raise AppError("TOO_MANY_FILES", f"At most {settings.max_files_per_upload} files per upload", 400)
    items: list[UploadItem] = []
    for upload in files:
        name = sanitize_filename(upload.filename)
        try:
            stored = store_upload(
                upload.file,
                upload.filename,
                upload.content_type,
                settings.upload_dir,
                settings.max_upload_bytes,
                settings.max_zip_uncompressed_mb * 1024 * 1024,
            )
        except ProcessingError as exc:
            items.append(
                UploadItem(filename=name, accepted=False, error=UploadError(code=exc.code.value, message=exc.message))
            )
            continue
        finally:
            upload.file.close()
        document = doc_repo.create_document(db, stored)
        db.commit()
        result = jobs.enqueue(db, document, settings, dispatcher)
        items.append(
            UploadItem(
                filename=stored.original_filename,
                accepted=True,
                document_id=document.id,
                job_id=result.job.id,
                status=document.status,
                duplicate_of_document_id=document.duplicate_of_document_id,
            )
        )
    accepted = sum(i.accepted for i in items)
    if accepted == 0:
        raise AppError(
            "UPLOAD_REJECTED",
            "No file was accepted",
            400,
            details=[{"filename": i.filename, **(i.error.model_dump() if i.error else {})} for i in items],
        )
    return UploadResponse(items=items, accepted=accepted, rejected=len(items) - accepted)


@router.get("", response_model=Page[DocumentSummary], summary="List documents with filters")
def list_documents(
    db: DbDep,
    paging: PageDep,
    status_: Annotated[DocumentStatus | None, Query(alias="status")] = None,
    file_type: FileType | None = None,
    filename: Annotated[str | None, Query(max_length=255, description="Case-insensitive substring")] = None,
) -> Page[DocumentSummary]:
    rows, total = doc_repo.list_documents(
        db, status=status_, file_type=file_type, filename=filename, offset=paging.offset, limit=paging.page_size
    )
    return Page(
        items=[DocumentSummary.model_validate(r) for r in rows],
        total=total,
        page=paging.page,
        page_size=paging.page_size,
    )


@router.get("/{document_id}", response_model=DocumentDetail, responses=NOT_FOUND, summary="Document detail")
def get_document(document_id: uuid.UUID, db: DbDep) -> DocumentDetail:
    document = _get(db, document_id)
    invoices, review, errors = doc_repo.document_counts(db, document_id)
    job = jobs.latest_job(db, document_id)
    return DocumentDetail(
        **DocumentSummary.model_validate(document).model_dump(),
        pages=[PageSummary.model_validate(p) for p in doc_repo.list_pages(db, document_id)],
        latest_job=JobOut.model_validate(job) if job else None,
        invoice_count=invoices,
        invoices_requiring_review=review,
        validation_error_count=errors,
    )


@router.get("/{document_id}/status", response_model=DocumentStatusOut, responses=NOT_FOUND, summary="Processing status")
def get_status(document_id: uuid.UUID, db: DbDep) -> DocumentStatusOut:
    document = _get(db, document_id)
    job = jobs.latest_job(db, document_id)
    return DocumentStatusOut(
        document_id=document.id,
        status=document.status,
        progress_pct=job.progress_pct if job else 0,
        stage=job.stage if job else None,
        job=JobOut.model_validate(job) if job else None,
    )


@router.get(
    "/{document_id}/pages/{page_number}", response_model=PageText, responses=NOT_FOUND, summary="Extracted page text"
)
def get_page(document_id: uuid.UUID, page_number: int, db: DbDep) -> PageText:
    _get(db, document_id)
    page = doc_repo.get_page(db, document_id, page_number)
    if page is None:
        raise AppError("NOT_FOUND", "Page not found", 404)
    return PageText.model_validate(page)


@router.get(
    "/{document_id}/invoices",
    response_model=Page[InvoiceOut],
    responses=NOT_FOUND,
    summary="Extracted invoices with line items and validation results (paginated, in document order)",
)
def get_invoices(document_id: uuid.UUID, db: DbDep, paging: PageDep) -> Page[InvoiceOut]:
    _get(db, document_id)
    invoices, total = inv_repo.list_document_invoices(db, document_id, paging.offset, paging.page_size)
    ids = [i.id for i in invoices]
    lines = inv_repo.line_items_for(db, ids)
    errors = inv_repo.validation_errors_for(db, ids)
    return Page[InvoiceOut](
        items=[invoice_out(i, lines[i.id], errors[i.id]) for i in invoices],
        total=total,
        page=paging.page,
        page_size=paging.page_size,
    )


def invoice_out(invoice, lines, errors) -> InvoiceOut:
    out = InvoiceOut.model_validate(invoice)
    out.review_reasons = list((invoice.raw_extraction or {}).get("review_reasons") or [])
    out.line_items = [LineItemOut.model_validate(li) for li in lines]
    out.validation_errors = [ValidationErrorOut.model_validate(e) for e in errors]
    return out


@router.get(
    "/{document_id}/validation-errors",
    response_model=Page[ValidationErrorOut],
    responses=NOT_FOUND,
    summary="Validation results for all invoices in the document",
)
def get_validation_errors(
    document_id: uuid.UUID,
    db: DbDep,
    paging: PageDep,
    severity: Annotated[str | None, Query(pattern="^(error|warning|info)$")] = None,
) -> Page[ValidationErrorOut]:
    _get(db, document_id)
    rows, total = inv_repo.list_validation_errors(
        db, document_id, severity=severity, offset=paging.offset, limit=paging.page_size
    )
    return Page(
        items=[ValidationErrorOut.model_validate(r) for r in rows],
        total=total,
        page=paging.page,
        page_size=paging.page_size,
    )


@router.get(
    "/{document_id}/history", response_model=Page[HistoryEvent], responses=NOT_FOUND, summary="Processing history"
)
def get_history(document_id: uuid.UUID, db: DbDep, paging: PageDep) -> Page[HistoryEvent]:
    _get(db, document_id)
    rows, total = doc_repo.list_history(db, document_id, paging.offset, paging.page_size)
    return Page(
        items=[HistoryEvent.model_validate(r) for r in rows], total=total, page=paging.page, page_size=paging.page_size
    )


@router.get(
    "/{document_id}/file",
    response_class=FileResponse,
    responses={200: {"content": {"application/octet-stream": {}}}, **NOT_FOUND},
    summary="Original uploaded file (for preview)",
)
def get_file(document_id: uuid.UUID, db: DbDep, settings: SettingsDep) -> FileResponse:
    document = _get(db, document_id)
    path = resolve_stored_path(settings.upload_dir, document.stored_path)
    if not path.is_file():
        raise AppError("FILE_MISSING", "The stored file is missing", 410)
    # The frontend previews the file in a frame, so framing is allowed for the configured origins only.
    ancestors = " ".join(settings.cors_origins) or "'none'"
    return FileResponse(
        path,
        media_type=document.mime_type,
        filename=document.original_filename,
        content_disposition_type="inline",
        headers={
            "Content-Security-Policy": f"default-src 'none'; img-src 'self' data:; style-src 'unsafe-inline'; "
            f"object-src 'self'; frame-ancestors {ancestors}",
            "Cache-Control": "private, max-age=300",
        },
    )


@router.post(
    "/{document_id}/reprocess",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=JobOut,
    responses={409: {"model": ErrorResponse, "description": "Job active, or confirmation needed"}, **NOT_FOUND},
    summary="Reprocess a failed or review-pending document",
)
def reprocess(
    document_id: uuid.UUID,
    db: DbDep,
    settings: SettingsDep,
    dispatcher: DispatcherDep,
    force: Annotated[
        bool,
        Query(description="Also allow completed documents and replace corrected invoices (correction history is kept)"),
    ] = False,
) -> JobOut:
    # Row lock until enqueue commits: a correction (which takes the same lock) cannot land between the
    # status/corrections check and the new job, so a non-forced reprocess never discards a fresh correction.
    document = _get(db, document_id, lock=True)
    if document.status in jobs.ACTIVE_STATUSES:
        raise AppError("JOB_ACTIVE", "The document is already queued or processing", 409)
    if document.status == "completed" and not force:
        raise AppError(
            "NOT_REPROCESSABLE", "Only failed or review-pending documents are reprocessed without force", 409
        )
    if inv_repo.has_corrections(db, document_id) and not force:
        raise AppError(
            "CORRECTIONS_EXIST",
            "Reprocessing replaces the corrected invoices (their correction history is kept); repeat with force=true",
            409,
        )
    result = jobs.enqueue(db, document, settings, dispatcher, job_type="reprocess")
    return JobOut.model_validate(result.job)
