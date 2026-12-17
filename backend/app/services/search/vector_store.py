"""Vector storage behind an interface. pgvector is the only implementation (by design)."""

from __future__ import annotations

import uuid
from abc import ABC, abstractmethod
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np
from sqlalchemy import delete, select, text
from sqlalchemy.orm import Session

from app.models import Document, DocumentEmbedding


@dataclass(slots=True, frozen=True)
class Chunk:
    page_number: int
    chunk_index: int
    content: str


@dataclass(slots=True, frozen=True)
class VectorHit:
    document_id: uuid.UUID
    document_name: str
    page_number: int
    chunk_index: int
    content: str
    score: float  # cosine similarity, -1..1 (vectors are normalized)


class VectorStore(ABC):
    @abstractmethod
    def delete_document(self, session: Session, document_id: uuid.UUID) -> None: ...

    @abstractmethod
    def add(
        self, session: Session, document_id: uuid.UUID, model_name: str, chunks: Sequence[Chunk], vectors: np.ndarray
    ) -> None: ...

    @abstractmethod
    def search(
        self,
        session: Session,
        vector: np.ndarray,
        model_name: str,
        k: int,
        document_ids: Sequence[uuid.UUID] | None = None,
    ) -> list[VectorHit]: ...


class PgVectorStore(VectorStore):
    """document_embeddings with an HNSW cosine index."""

    def delete_document(self, session: Session, document_id: uuid.UUID) -> None:
        session.execute(delete(DocumentEmbedding).where(DocumentEmbedding.document_id == document_id))

    def add(
        self, session: Session, document_id: uuid.UUID, model_name: str, chunks: Sequence[Chunk], vectors: np.ndarray
    ) -> None:
        if len(chunks) != len(vectors):
            raise ValueError("one vector per chunk")
        session.add_all(
            DocumentEmbedding(
                document_id=document_id,
                page_number=c.page_number,
                chunk_index=c.chunk_index,
                content=c.content,
                embedding=v.tolist(),
                model_name=model_name,
            )
            for c, v in zip(chunks, vectors, strict=True)
        )

    def search(
        self,
        session: Session,
        vector: np.ndarray,
        model_name: str,
        k: int,
        document_ids: Sequence[uuid.UUID] | None = None,
    ) -> list[VectorHit]:
        k = int(k)
        # Integers only, so the f-string cannot inject SQL. SET LOCAL lasts until the transaction ends.
        session.execute(text(f"SET LOCAL hnsw.ef_search = {max(40, 2 * k)}"))
        # Every query filters (model_name, and optionally documents). Without iterative scan, HNSW returns
        # ef_search candidates and the filter can leave fewer than k; pgvector 0.8 keeps scanning instead.
        session.execute(text("SET LOCAL hnsw.iterative_scan = relaxed_order"))
        dist = DocumentEmbedding.embedding.cosine_distance(vector.tolist()).label("distance")
        stmt = (
            select(
                DocumentEmbedding.document_id,
                Document.original_filename,
                DocumentEmbedding.page_number,
                DocumentEmbedding.chunk_index,
                DocumentEmbedding.content,
                dist,
            )
            .join(Document, Document.id == DocumentEmbedding.document_id)
            .where(DocumentEmbedding.model_name == model_name)
            .order_by(dist)
            .limit(k)
        )
        if document_ids:
            stmt = stmt.where(DocumentEmbedding.document_id.in_(list(document_ids)))
        rows = session.execute(stmt).all()
        hits = [
            VectorHit(d, n, p, c, content, round(1.0 - float(distance), 4)) for d, n, p, c, content, distance in rows
        ]
        # relaxed_order can return rows slightly out of order.
        return sorted(hits, key=lambda h: (-h.score, str(h.document_id), h.page_number, h.chunk_index))
