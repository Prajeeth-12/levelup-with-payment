from typing import Generic, Optional, Type, TypeVar

from sqlalchemy import select
from sqlalchemy.orm import Session

T = TypeVar("T")


class BaseRepository(Generic[T]):
    """Generic repository providing common CRUD operations for ORM entities."""

    def __init__(self, session: Session, model: Type[T]):
        self.session = session
        self.model = model

    async def get(self, entity_id: str) -> Optional[T]:
        return self.session.get(self.model, entity_id)

    def add(self, entity: T) -> T:
        self.session.add(entity)
        return entity

    def delete(self, entity: T) -> None:
        self.session.delete(entity)

    def list_by_user(self, user_id: str) -> list[T]:
        stmt = select(self.model).where(self.model.user_id == user_id)
        return list(self.session.execute(stmt).scalars().all())
