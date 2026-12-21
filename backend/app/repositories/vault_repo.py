from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.domain.models import NoteLink, VaultNote
from app.repositories.base import BaseRepository


class VaultRepository(BaseRepository[VaultNote]):
    def __init__(self, session: Session):
        super().__init__(session, VaultNote)

    def list_by_user(self, user_id: str) -> list[VaultNote]:
        stmt = (
            select(VaultNote)
            .options(selectinload(VaultNote.outgoing_links))
            .where(VaultNote.user_id == user_id)
            .order_by(VaultNote.file_path)
        )
        return list(self.session.execute(stmt).scalars().all())

    def get_by_path(self, user_id: str, file_path: str) -> Optional[VaultNote]:
        stmt = (
            select(VaultNote)
            .options(selectinload(VaultNote.outgoing_links))
            .where(VaultNote.user_id == user_id, VaultNote.file_path == file_path)
        )
        return self.session.execute(stmt).scalar_one_or_none()

    def list_links_by_user(self, user_id: str) -> list[NoteLink]:
        stmt = select(NoteLink).where(NoteLink.user_id == user_id)
        return list(self.session.execute(stmt).scalars().all())

    def list_backlinks(self, user_id: str, note_id: str) -> list[VaultNote]:
        stmt = (
            select(VaultNote)
            .join(NoteLink, NoteLink.source_note_id == VaultNote.id)
            .where(NoteLink.user_id == user_id, NoteLink.target_note_id == note_id)
            .order_by(VaultNote.title)
        )
        return list(self.session.execute(stmt).scalars().all())

    def search(self, user_id: str, query_text: str, limit: int = 8) -> list[VaultNote]:
        q = f"%{query_text.strip()}%"
        stmt = (
            select(VaultNote)
            .where(
                VaultNote.user_id == user_id,
                (VaultNote.title.ilike(q)) | (VaultNote.content_excerpt.ilike(q)),
            )
            .limit(limit)
        )
        return list(self.session.execute(stmt).scalars().all())
