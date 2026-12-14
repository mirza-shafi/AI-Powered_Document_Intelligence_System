"""Read queries for cross-verification runs and results."""

from __future__ import annotations

import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session, aliased

from app.models import Document, VerificationResult, VerificationRun


def document_names(session: Session, ids: set[uuid.UUID]) -> dict[uuid.UUID, str]:
    if not ids:
        return {}
    return dict(session.execute(select(Document.id, Document.original_filename).where(Document.id.in_(ids))).all())


def list_runs(
    session: Session, *, offset: int, limit: int, document_id: uuid.UUID | None = None
) -> tuple[list[tuple[VerificationRun, str, str]], int]:
    left, right = aliased(Document), aliased(Document)
    base = (
        select(VerificationRun, left.original_filename, right.original_filename)
        .join(left, left.id == VerificationRun.left_document_id)
        .join(right, right.id == VerificationRun.right_document_id)
    )
    if document_id:
        base = base.where(
            (VerificationRun.left_document_id == document_id) | (VerificationRun.right_document_id == document_id)
        )
    total = session.scalar(select(func.count()).select_from(base.with_only_columns(VerificationRun.id).subquery()))
    rows = session.execute(base.order_by(VerificationRun.created_at.desc()).offset(offset).limit(limit)).all()
    return [(r, ln, rn) for r, ln, rn in rows], total or 0


def list_results(
    session: Session,
    run_id: uuid.UUID,
    *,
    offset: int,
    limit: int,
    outcome: str | None = None,
    requires_review: bool | None = None,
) -> tuple[list[VerificationResult], int]:
    base = select(VerificationResult).where(VerificationResult.run_id == run_id)
    if outcome:
        base = base.where(VerificationResult.outcome == outcome)
    if requires_review is not None:
        base = base.where(VerificationResult.requires_review.is_(requires_review))
    total = session.scalar(select(func.count()).select_from(base.subquery())) or 0
    rows = session.scalars(base.order_by(VerificationResult.id).offset(offset).limit(limit))
    return list(rows), total
