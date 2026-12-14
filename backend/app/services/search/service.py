"""Index document pages for semantic search, and run semantic queries."""

from __future__ import annotations

import uuid
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.core.config import Settings
from app.repositories import documents as doc_repo
from app.services.search.chunking import chunk_text
from app.services.search.embedder import Embedder
from app.services.search.vector_store import Chunk, VectorHit, VectorStore

MAX_QUERY_CHARS = 1000


@dataclass(slots=True)
class IndexSummary:
    chunks: int = 0
    pages: int = 0


def build_chunks(pages: Sequence[tuple[int, str]], settings: Settings) -> list[Chunk]:
    out: list[Chunk] = []
    for page_number, text in pages:
        for i, piece in enumerate(chunk_text(text, settings.chunk_size_chars, settings.chunk_overlap_chars)):
            out.append(Chunk(page_number, i, piece))
    return out


def index_document(
    session: Session,
    document_id: uuid.UUID,
    settings: Settings,
    embedder: Embedder,
    store: VectorStore,
    on_batch: Callable[[int, int], None] | None = None,
) -> IndexSummary:
    """Replace the document's chunks. Encodes in batches so a large document keeps memory flat;
    the caller commits (the whole replacement is one transaction)."""
    pages = doc_repo.list_page_texts(session, document_id)
    chunks = build_chunks(pages, settings)
    store.delete_document(session, document_id)
    batch = settings.embedding_batch_size
    for start in range(0, len(chunks), batch):
        part = chunks[start : start + batch]
        store.add(session, document_id, embedder.name, part, embedder.encode([c.content for c in part]))
        session.flush()
        if on_batch:
            on_batch(start + len(part), len(chunks))
    return IndexSummary(chunks=len(chunks), pages=sum(1 for _, t in pages if t.strip()))


def semantic_search(
    session: Session,
    query: str,
    settings: Settings,
    embedder: Embedder,
    store: VectorStore,
    *,
    k: int = 10,
    document_ids: Sequence[uuid.UUID] | None = None,
    min_score: float = 0.0,
) -> list[VectorHit]:
    query = " ".join(query.split())[:MAX_QUERY_CHARS]
    if not query:
        return []
    vector = embedder.encode([query])[0]
    k = max(1, min(k, settings.semantic_max_results))
    hits = store.search(session, vector, embedder.name, k, document_ids)
    return [h for h in hits if h.score >= min_score]
