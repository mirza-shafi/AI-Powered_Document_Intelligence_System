"""Cross-verification: compare the invoices of two processed documents."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Query, status

from app.api.deps import DbDep, PageDep, SettingsDep
from app.core.errors import AppError
from app.models import VerificationRun
from app.repositories import verification as ver_repo
from app.schemas.common import Page
from app.schemas.errors import ErrorResponse
from app.schemas.verification import Outcome, VerificationRequest, VerificationResultOut, VerificationRunOut
from app.services.verification.service import run_verification

router = APIRouter(prefix="/api/v1/verifications", tags=["verification"])
NOT_FOUND = {404: {"model": ErrorResponse, "description": "Not found"}}


def _out(run: VerificationRun, names: dict[uuid.UUID, str]) -> VerificationRunOut:
    out = VerificationRunOut.model_validate(run)
    out.left_document_name = names.get(run.left_document_id)
    out.right_document_name = names.get(run.right_document_id)
    return out


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    response_model=VerificationRunOut,
    responses={
        **NOT_FOUND,
        409: {"model": ErrorResponse, "description": "A document is not processed yet"},
        422: {"model": ErrorResponse, "description": "Invalid combination or too many invoices"},
    },
    summary="Run a cross-verification (PDF-to-PDF or PDF-to-spreadsheet)",
)
def create_verification(body: VerificationRequest, db: DbDep, settings: SettingsDep) -> VerificationRunOut:
    run = run_verification(db, body.left_document_id, body.right_document_id, settings)
    names = ver_repo.document_names(db, {run.left_document_id, run.right_document_id})
    return _out(run, names)


@router.get("", response_model=Page[VerificationRunOut], summary="List verification runs")
def list_verifications(
    db: DbDep, paging: PageDep, document_id: Annotated[uuid.UUID | None, Query()] = None
) -> Page[VerificationRunOut]:
    rows, total = ver_repo.list_runs(db, offset=paging.offset, limit=paging.page_size, document_id=document_id)
    items = [_out(r, {r.left_document_id: ln, r.right_document_id: rn}) for r, ln, rn in rows]
    return Page(items=items, total=total, page=paging.page, page_size=paging.page_size)


def _get(db: DbDep, run_id: uuid.UUID) -> VerificationRun:
    run = db.get(VerificationRun, run_id)
    if run is None:
        raise AppError("NOT_FOUND", "Verification run not found", 404)
    return run


@router.get("/{run_id}", response_model=VerificationRunOut, responses=NOT_FOUND, summary="Verification run")
def get_verification(run_id: uuid.UUID, db: DbDep) -> VerificationRunOut:
    run = _get(db, run_id)
    return _out(run, ver_repo.document_names(db, {run.left_document_id, run.right_document_id}))


@router.get(
    "/{run_id}/results",
    response_model=Page[VerificationResultOut],
    responses=NOT_FOUND,
    summary="Results of a verification run",
)
def list_verification_results(
    run_id: uuid.UUID,
    db: DbDep,
    paging: PageDep,
    outcome: Outcome | None = None,
    requires_review: bool | None = None,
) -> Page[VerificationResultOut]:
    _get(db, run_id)
    rows, total = ver_repo.list_results(
        db, run_id, offset=paging.offset, limit=paging.page_size, outcome=outcome, requires_review=requires_review
    )
    return Page(
        items=[VerificationResultOut.model_validate(r) for r in rows],
        total=total,
        page=paging.page,
        page_size=paging.page_size,
    )
