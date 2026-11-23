from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.exc import SQLAlchemyError

from app.api.deps import DB, CurrentUser
from app.api.v1.entries import repository
from app.api.v1.entries.schemas import (
    EntryCreate,
    EntryPage,
    EntryRead,
    EntryUpdate,
    SortField,
    SortOrder,
    StreakRead,
    TagMatch,
)
from app.api.v1.users.repository import get_by_username
from app.models import Difficulty, Entry, User

router = APIRouter(prefix="/entries", tags=["entries"])


class EntryFilters:
    """Filtros compartidos entre el listado y /random."""

    def __init__(
        self,
        q: Annotated[str | None, Query(max_length=100, description="Busca en título y contenido")] = None,
        tags: Annotated[list[str] | None, Query(description="Uno o más tags (?tags=python&tags=sql)")] = None,
        tag_match: Annotated[TagMatch, Query(description="'any': alguno de los tags, 'all': todos")] = TagMatch.any,
        language: Annotated[str | None, Query(max_length=30)] = None,
        difficulty: Difficulty | None = None,
        author: Annotated[str | None, Query(max_length=30, description="Nombre de usuario del autor")] = None,
    ):
        self.q = q
        self.tags = tags
        self.tag_match = tag_match
        self.language = language
        self.difficulty = difficulty
        self.author = author

    def as_dict(self) -> dict:
        return vars(self)


Filters = Annotated[EntryFilters, Depends()]


def _not_found(slug: str) -> HTTPException:
    return HTTPException(status.HTTP_404_NOT_FOUND, detail=f"No existe la entry '{slug}'")


def _persistence_error() -> HTTPException:
    return HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Error al guardar en la base de datos")


def _get_own_entry(db, slug: str, user: User) -> Entry:
    try:
        entry = repository.get_by_slug(db, slug)
    except repository.EntryNotFound:
        raise _not_found(slug)
    if entry.author_id != user.id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail="Solo el autor puede modificar esta entry")
    return entry


@router.get("", response_model=EntryPage, summary="Listar entries")
def list_entries(
    db: DB,
    filters: Filters,
    page: Annotated[int, Query(ge=1)] = 1,
    size: Annotated[int, Query(ge=1, le=50)] = 10,
    sort: SortField = SortField.learned_on,
    order: SortOrder = SortOrder.desc,
):
    items, total, pages = repository.list_entries(
        db, page=page, size=size, sort=sort, order=order, **filters.as_dict()
    )
    return EntryPage(
        items=[EntryRead.model_validate(e) for e in items], total=total, page=page, size=size, pages=pages
    )


@router.get("/random", response_model=EntryRead, summary="Una entry al azar (para repasar)")
def random_entry(db: DB, filters: Filters):
    try:
        return repository.get_random(db, **filters.as_dict())
    except repository.EntryNotFound:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="No hay entries que coincidan")


@router.get("/streak", response_model=StreakRead, summary="Racha de días seguidos aprendiendo")
def streak(
    db: DB,
    author: Annotated[str | None, Query(max_length=30, description="Racha de un usuario (si no, de todos)")] = None,
):
    if author is None:
        return repository.get_streak(db)
    user = get_by_username(db, author)
    if user is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=f"No existe el usuario '{author}'")
    return repository.get_streak(db, author_id=user.id)


@router.get("/{slug}", response_model=EntryRead, summary="Ver una entry")
def get_entry(slug: str, db: DB):
    try:
        return repository.get_by_slug(db, slug)
    except repository.EntryNotFound:
        raise _not_found(slug)


@router.post("", response_model=EntryRead, status_code=status.HTTP_201_CREATED, summary="Crear una entry")
def create_entry(data: EntryCreate, db: DB, user: CurrentUser):
    try:
        return repository.create_entry(db, data, author=user)
    except SQLAlchemyError:
        db.rollback()
        raise _persistence_error()


@router.put("/{slug}", response_model=EntryRead, summary="Editar una entry (solo el autor)")
def update_entry(slug: str, data: EntryUpdate, db: DB, user: CurrentUser):
    entry = _get_own_entry(db, slug, user)
    try:
        return repository.update_entry(db, entry, data)
    except SQLAlchemyError:
        db.rollback()
        raise _persistence_error()


@router.delete("/{slug}", status_code=status.HTTP_204_NO_CONTENT, summary="Borrar una entry (solo el autor)")
def delete_entry(slug: str, db: DB, user: CurrentUser) -> None:
    entry = _get_own_entry(db, slug, user)
    repository.delete_entry(db, entry)
