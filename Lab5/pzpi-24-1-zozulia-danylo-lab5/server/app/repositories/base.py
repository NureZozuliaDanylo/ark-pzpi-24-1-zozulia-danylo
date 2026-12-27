"""Generic repository: CRUD operations over one SQLAlchemy model."""

from collections.abc import Mapping, Sequence
from typing import Any

from sqlalchemy import Select, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from sqlalchemy.sql.elements import ColumnElement

from app.core.errors import AlreadyExistsError, AppError, ConflictError, NotFoundError
from app.models import Base

UNIQUE_VIOLATION_SQLSTATE = "23505"


class Repository[ModelT: Base]:
    """CRUD operations for the model given by the subclass.

    Write methods only flush changes to the database: constraint violations
    surface immediately, while the transaction stays open. The service that
    runs a business operation commits it once, so the operation is atomic.
    """

    model: type[ModelT]
    entity_name: str

    def __init__(self, session: Session) -> None:
        self.session = session

    # ------------------------------------------------------------ read
    def get(self, entity_id: Any) -> ModelT:
        """Return the entity by primary key or raise NotFoundError."""
        entity = self.session.get(self.model, entity_id)
        if entity is None:
            raise NotFoundError(self.entity_name)
        return entity

    def find(self, entity_id: Any) -> ModelT | None:
        """Return the entity by primary key or None."""
        return self.session.get(self.model, entity_id)

    def find_one(self, **filters: Any) -> ModelT | None:
        """Return the first entity whose columns equal the given values."""
        statement = select(self.model).filter_by(**filters).limit(1)
        return self.session.scalars(statement).first()

    def list(
        self,
        statement: Select[tuple[ModelT]] | None = None,
        *,
        order_by: Sequence[ColumnElement[Any]] = (),
        limit: int = 50,
        offset: int = 0,
        **filters: Any,
    ) -> Sequence[ModelT]:
        """Return a page of entities filtered by equality; ordered by id unless order_by is given."""
        query = statement if statement is not None else select(self.model)
        if filters:
            query = query.filter_by(**filters)
        ordering = order_by or tuple(self.model.__mapper__.primary_key)
        return self.session.scalars(query.order_by(*ordering).limit(limit).offset(offset)).all()

    def count(self, *conditions: ColumnElement[bool]) -> int:
        """Number of entities that match all conditions."""
        statement = select(func.count()).select_from(self.model).where(*conditions)
        return self.session.scalar(statement) or 0

    # ------------------------------------------------------------ write
    def create(self, data: Mapping[str, Any]) -> ModelT:
        """Insert a new entity built from the data mapping."""
        return self.add(self.model(**data))

    def add(self, entity: ModelT) -> ModelT:
        """Insert an already constructed entity; its id is available after the call."""
        self.session.add(entity)
        self.flush()
        return entity

    def update(self, entity: ModelT, data: Mapping[str, Any]) -> ModelT:
        """Apply changed fields to the entity; keys with None are ignored."""
        for field, value in data.items():
            if value is not None:
                setattr(entity, field, value)
        self.flush()
        return entity

    def delete(self, entity: ModelT) -> None:
        """Delete the entity (dependent rows are removed by cascades)."""
        self.session.delete(entity)
        self.flush()

    def flush(self) -> None:
        """Send pending changes and convert integrity violations into 409 errors."""
        try:
            self.session.flush()
        except IntegrityError as error:
            self.session.rollback()
            raise integrity_error_to_app_error(error, self.entity_name) from error


def integrity_error_to_app_error(error: IntegrityError, entity_name: str) -> AppError:
    """Map a database constraint violation to a localized application error."""
    if _is_unique_violation(error):
        return AlreadyExistsError(entity_name)
    return ConflictError("integrity_violation")


def _is_unique_violation(error: IntegrityError) -> bool:
    """Detect a UNIQUE violation in PostgreSQL (SQLSTATE 23505) or SQLite."""
    if getattr(error.orig, "sqlstate", None) == UNIQUE_VIOLATION_SQLSTATE:
        return True
    return "UNIQUE constraint failed" in str(error.orig)
