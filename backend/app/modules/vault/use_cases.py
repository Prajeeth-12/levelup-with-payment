from dataclasses import dataclass
from typing import Iterable, List, Optional

from fastapi import HTTPException

from app.adapters.storage.blob_store import BlobStore
from app.core.config import settings
from app.core.database import UnitOfWork
from app.domain.markdown_parser import ParsedMarkdown, parse_markdown
from app.domain.models import ActivityLog, NoteLink, VaultNote
from app.domain.rules import slugify

FREE_VAULT_NOTE_LIMIT = 20


@dataclass(frozen=True)
class SyncFileInput:
    file_path: str
    content: str
    task_id: Optional[str] = None


class SyncVaultUseCase:
    """Incrementally syncs markdown notes to BlobStore (S3/local) and 3NF RDS tables."""

    def __init__(self, uow: UnitOfWork, store: BlobStore):
        self.uow = uow
        self.store = store

    def _match_user_skill_id(self, user_id: str, parsed: ParsedMarkdown) -> Optional[str]:
        skills = self.uow.skills.list_with_details(user_id)
        candidates = {parsed.title.lower(), parsed.file_path.rsplit("/", 1)[-1].removesuffix(".md").lower()}
        if parsed.skill_name:
            candidates.add(parsed.skill_name.lower())
        for us in skills:
            if us.skill and (us.skill.name.lower() in candidates or us.skill.slug in {slugify(c) for c in candidates}):
                return us.id
        return None

    def _match_task_id(
        self,
        user_id: str,
        file_path: str,
        explicit_task_id: Optional[str] = None,
    ) -> Optional[str]:
        tasks = self.uow.tasks.list_by_user(user_id)
        if explicit_task_id:
            for t in tasks:
                if t.id == explicit_task_id:
                    return t.id
        norm = file_path.replace("\\", "/").strip("/")
        for t in tasks:
            if t.vault_folder and norm.startswith(f"{t.vault_folder.strip('/')}/"):
                return t.id
        return None

    async def execute(self, user_id: str, files: Iterable[SyncFileInput], prune: bool = False) -> dict:
        self.uow.users.ensure_user(user_id)
        file_list = list(files)

        existing_notes = {n.file_path: n for n in self.uow.vault.list_by_user(user_id)}
        incoming_paths: set[str] = set()
        parsed_items: list[tuple[ParsedMarkdown, str, Optional[str]]] = []

        for item in file_list:
            parsed = parse_markdown(item.file_path, item.content)
            incoming_paths.add(parsed.file_path)
            parsed_items.append((parsed, item.content, item.task_id))

        # Enforce Free tier 20-note limit when billing is enabled
        if settings.BILLING_ENABLED:
            plan = self.uow.billing.get_effective_plan(user_id)
            if plan and not plan.ai_features_enabled:
                projected = len(incoming_paths) if prune else len(set(existing_notes) | incoming_paths)
                if projected > FREE_VAULT_NOTE_LIMIT:
                    raise HTTPException(
                        status_code=402,
                        detail=f"Free tier supports up to {FREE_VAULT_NOTE_LIMIT} synced vault notes. Upgrade to Pro for unlimited notes.",
                    )

        added = updated = skipped = deleted = 0
        pending_links: list[tuple[VaultNote, List[str]]] = []

        for parsed, raw_content, explicit_task_id in parsed_items:
            s3_key = f"vaults/{user_id}/{parsed.file_path}"
            existing = existing_notes.get(parsed.file_path)
            task_id = self._match_task_id(user_id, parsed.file_path, explicit_task_id)

            if existing and existing.content_hash == parsed.content_hash and existing.task_id == task_id:
                skipped += 1
                continue

            self.store.put_object(s3_key, raw_content.encode("utf-8"))
            skill_id = self._match_user_skill_id(user_id, parsed)

            if existing:
                existing.title = parsed.title
                existing.s3_key = s3_key
                existing.tags_json = parsed.tags
                existing.open_tasks_json = parsed.open_tasks
                existing.content_excerpt = parsed.excerpt
                existing.content_hash = parsed.content_hash
                existing.user_skill_id = skill_id
                existing.task_id = task_id
                existing.outgoing_links.clear()
                self.uow.session.flush()
                note_obj = existing
                updated += 1
            else:
                note_obj = VaultNote(
                    user_id=user_id,
                    user_skill_id=skill_id,
                    task_id=task_id,
                    file_path=parsed.file_path,
                    title=parsed.title,
                    s3_key=s3_key,
                    tags_json=parsed.tags,
                    open_tasks_json=parsed.open_tasks,
                    content_excerpt=parsed.excerpt,
                    content_hash=parsed.content_hash,
                )
                self.uow.vault.add(note_obj)
                self.uow.session.flush()
                added += 1

            pending_links.append((note_obj, parsed.wikilinks))

        if prune:
            for path, old_note in existing_notes.items():
                if path not in incoming_paths:
                    self.store.delete_object(old_note.s3_key)
                    self.uow.vault.delete(old_note)
                    deleted += 1
            self.uow.session.flush()

        # Resolve [[wikilinks]] against all user notes
        all_notes = self.uow.vault.list_by_user(user_id)
        by_title = {n.title.lower(): n.id for n in all_notes}
        by_stem = {n.file_path.rsplit("/", 1)[-1].removesuffix(".md").lower(): n.id for n in all_notes}

        for note_obj, wikilinks in pending_links:
            for target_title in wikilinks:
                key = target_title.lower()
                target_id = by_title.get(key) or by_stem.get(key)
                note_obj.outgoing_links.append(
                    NoteLink(
                        user_id=user_id,
                        source_note_id=note_obj.id,
                        target_title=target_title,
                        target_note_id=target_id,
                    )
                )

        if added or updated or deleted:
            self.uow.activities.add(
                ActivityLog(
                    user_id=user_id,
                    event_type="VAULT_SYNCED",
                    payload={"added": added, "updated": updated, "deleted": deleted},
                )
            )
        await self.uow.commit()
        return {"added": added, "updated": updated, "skipped": skipped, "deleted": deleted}
