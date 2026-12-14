"""Shared FastAPI dependencies. Tests override these to point at a disposable database or a fake dispatcher."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Query
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.db import get_db
from app.core.errors import AppError
from app.services.jobs import Dispatcher, celery_dispatcher
from app.services.search.embedder import Embedder, get_embedder
from app.services.search.vector_store import PgVectorStore, VectorStore


def get_dispatcher() -> Dispatcher:
    return celery_dispatcher


def get_search_embedder(settings: Annotated[Settings, Depends(get_settings)]) -> Embedder:
    """The model loads on the first semantic query in this process, not at startup."""
    if not settings.embeddings_enabled:
        raise AppError("SEMANTIC_SEARCH_DISABLED", "Semantic search is turned off (EMBEDDINGS_ENABLED=false)", 503)
    return get_embedder(settings.embedding_model, settings.embedding_batch_size)


def get_vector_store() -> VectorStore:
    return PgVectorStore()


SettingsDep = Annotated[Settings, Depends(get_settings)]
DbDep = Annotated[Session, Depends(get_db)]
DispatcherDep = Annotated[Dispatcher, Depends(get_dispatcher)]
EmbedderDep = Annotated[Embedder, Depends(get_search_embedder)]
VectorStoreDep = Annotated[VectorStore, Depends(get_vector_store)]


@dataclass(frozen=True, slots=True)
class Pagination:
    page: int
    page_size: int

    @property
    def offset(self) -> int:
        return (self.page - 1) * self.page_size


def pagination(
    settings: SettingsDep,
    page: Annotated[int, Query(ge=1, le=100_000)] = 1,
    page_size: Annotated[int, Query(ge=1, le=1000)] = 25,
) -> Pagination:
    return Pagination(page=page, page_size=min(page_size, settings.api_max_page_size))


PageDep = Annotated[Pagination, Depends(pagination)]
