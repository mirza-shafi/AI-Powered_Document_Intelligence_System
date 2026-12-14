"""Shared FastAPI dependencies. Tests override these to point at a disposable database or a fake dispatcher."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Query
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.db import get_db
from app.services.jobs import Dispatcher, celery_dispatcher


def get_dispatcher() -> Dispatcher:
    return celery_dispatcher


SettingsDep = Annotated[Settings, Depends(get_settings)]
DbDep = Annotated[Session, Depends(get_db)]
DispatcherDep = Annotated[Dispatcher, Depends(get_dispatcher)]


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
