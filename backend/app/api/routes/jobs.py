"""Processing queue, processing history across documents, and dashboard statistics."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Query

from app.api.deps import DbDep, PageDep
from app.repositories import documents as doc_repo
from app.schemas.common import Page
from app.schemas.documents import DashboardStats, DocumentStatus, HistoryEvent, HistoryListItem, JobListItem, JobOut

router = APIRouter(prefix="/api/v1", tags=["jobs"])


@router.get("/jobs", response_model=Page[JobListItem], summary="Processing queue")
def list_jobs(
    db: DbDep,
    paging: PageDep,
    status: DocumentStatus | None = None,
    document_id: Annotated[uuid.UUID | None, Query()] = None,
) -> Page[JobListItem]:
    rows, total = doc_repo.list_jobs(
        db, status=status, document_id=document_id, offset=paging.offset, limit=paging.page_size
    )
    items = [JobListItem(**JobOut.model_validate(job).model_dump(), document_filename=name) for job, name in rows]
    return Page(items=items, total=total, page=paging.page, page_size=paging.page_size)


@router.get("/stats", response_model=DashboardStats, summary="Dashboard statistics (counts from the database)")
def stats(db: DbDep) -> DashboardStats:
    return DashboardStats(**doc_repo.dashboard_stats(db))


@router.get("/history", response_model=Page[HistoryListItem], summary="Processing history across all documents")
def list_history(
    db: DbDep,
    paging: PageDep,
    event: Annotated[str | None, Query(max_length=64, pattern=r"^[a-z_]+$")] = None,
    document_id: Annotated[uuid.UUID | None, Query()] = None,
) -> Page[HistoryListItem]:
    rows, total = doc_repo.list_all_history(
        db, offset=paging.offset, limit=paging.page_size, event=event, document_id=document_id
    )
    items = [
        HistoryListItem(**HistoryEvent.model_validate(h).model_dump(), document_id=h.document_id, document_filename=n)
        for h, n in rows
    ]
    return Page(items=items, total=total, page=paging.page, page_size=paging.page_size)
