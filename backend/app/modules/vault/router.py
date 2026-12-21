import io
import zipfile
from typing import List
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from app.adapters.storage.blob_store import BlobStore, get_blob_store
from app.core.database import UnitOfWork, get_uow
from app.core.security import AuthUser, get_current_user
from app.domain.enums import PriorityLevel
from app.domain.models import Task, VaultNote
from app.modules.vault.use_cases import SyncFileInput, SyncVaultUseCase

router = APIRouter(prefix="/api/v1/vault", tags=["Knowledge Vault"])


class VaultFileIn(BaseModel):
    file_path: str = Field(..., min_length=1, max_length=300)
    content: str = ""


class VaultSyncIn(BaseModel):
    files: List[VaultFileIn] = Field(default_factory=list)
    prune: bool = False


def _serialize_note_summary(note: VaultNote) -> dict:
    return {
        "id": note.id,
        "file_path": note.file_path,
        "title": note.title,
        "s3_key": note.s3_key,
        "user_skill_id": note.user_skill_id,
        "tags": note.tags_json or [],
        "open_tasks": note.open_tasks_json or [],
        "excerpt": note.content_excerpt,
        "links": [
            {"target_title": lk.target_title, "target_note_id": lk.target_note_id}
            for lk in (note.outgoing_links or [])
        ],
        "updated_at": note.updated_at.isoformat() if note.updated_at else None,
    }


@router.get("/notes")
async def list_vault_notes(
    user: AuthUser = Depends(get_current_user),
    uow: UnitOfWork = Depends(get_uow),
):
    return [_serialize_note_summary(n) for n in uow.vault.list_by_user(user.uid)]


@router.get("/search")
async def search_vault_notes(
    q: str = Query(..., min_length=1),
    user: AuthUser = Depends(get_current_user),
    uow: UnitOfWork = Depends(get_uow),
):
    return [_serialize_note_summary(n) for n in uow.vault.search(user.uid, q)]


@router.get("/export")
async def export_vault_bundle(
    user: AuthUser = Depends(get_current_user),
    uow: UnitOfWork = Depends(get_uow),
    store: BlobStore = Depends(get_blob_store),
):
    notes = uow.vault.list_by_user(user.uid)
    active_rm = uow.roadmaps.get_active(user.uid)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        for note in notes:
            raw = store.get_object(note.s3_key)
            text_data = raw.decode("utf-8") if raw is not None else f"# {note.title}\n\n{note.content_excerpt}\n"
            zf.writestr(note.file_path, text_data)
        if active_rm:
            lines = [f"# {active_rm.title}", ""]
            for p in active_rm.phases or []:
                mark = "x" if p.status.value == "COMPLETED" else " "
                lines.append(f"- [{mark}] {p.title} ({p.estimated_hours}h)")
            zf.writestr("LevelUP/Active_Roadmap.md", "\n".join(lines) + "\n")
    buf.seek(0)
    return StreamingResponse(
        buf,
        media_type="application/zip",
        headers={"Content-Disposition": 'attachment; filename="levelup-vault.zip"'},
    )


@router.post("/notes/{note_id}/extract-tasks")
async def extract_tasks_from_note(
    note_id: str,
    user: AuthUser = Depends(get_current_user),
    uow: UnitOfWork = Depends(get_uow),
):
    note = await uow.vault.get(note_id)
    if not note or note.user_id != user.uid:
        raise HTTPException(status_code=404, detail="Vault note not found")

    existing_titles = {t.title.lower() for t in uow.tasks.list_by_user(user.uid)}
    created = []
    for title in note.open_tasks_json or []:
        if title.lower() in existing_titles:
            continue
        t = Task(
            user_id=user.uid,
            user_skill_id=note.user_skill_id,
            title=title[:200],
            notes=f"Extracted from vault note: {note.file_path}",
            priority=PriorityLevel.MEDIUM,
        )
        uow.tasks.add(t)
        created.append(t)
        existing_titles.add(title.lower())

    await uow.commit()
    return {"created_count": len(created), "tasks": [{"id": t.id, "title": t.title} for t in created]}


@router.get("/notes/{note_id}")
async def get_vault_note(
    note_id: str,
    user: AuthUser = Depends(get_current_user),
    uow: UnitOfWork = Depends(get_uow),
    store: BlobStore = Depends(get_blob_store),
):
    note = await uow.vault.get(note_id)
    if not note or note.user_id != user.uid:
        raise HTTPException(status_code=404, detail="Vault note not found")

    raw_bytes = store.get_object(note.s3_key)
    content = raw_bytes.decode("utf-8") if raw_bytes is not None else note.content_excerpt
    backlinks = uow.vault.list_backlinks(user.uid, note.id)

    return {
        **_serialize_note_summary(note),
        "content": content,
        "backlinks": [{"id": b.id, "title": b.title, "file_path": b.file_path} for b in backlinks],
    }


@router.put("/notes")
async def save_single_note(
    body: VaultFileIn,
    user: AuthUser = Depends(get_current_user),
    uow: UnitOfWork = Depends(get_uow),
    store: BlobStore = Depends(get_blob_store),
):
    use_case = SyncVaultUseCase(uow, store)
    await use_case.execute(
        user.uid,
        [SyncFileInput(file_path=body.file_path, content=body.content)],
        prune=False,
    )
    saved = uow.vault.get_by_path(user.uid, body.file_path.replace("\\", "/").strip().lstrip("/"))
    return _serialize_note_summary(saved) if saved else {"saved": True}


@router.post("/sync")
async def sync_vault(
    body: VaultSyncIn,
    user: AuthUser = Depends(get_current_user),
    uow: UnitOfWork = Depends(get_uow),
    store: BlobStore = Depends(get_blob_store),
):
    use_case = SyncVaultUseCase(uow, store)
    return await use_case.execute(
        user.uid,
        [SyncFileInput(file_path=f.file_path, content=f.content) for f in body.files],
        prune=body.prune,
    )


@router.delete("/notes/{note_id}")
async def delete_vault_note(
    note_id: str,
    user: AuthUser = Depends(get_current_user),
    uow: UnitOfWork = Depends(get_uow),
    store: BlobStore = Depends(get_blob_store),
):
    note = await uow.vault.get(note_id)
    if not note or note.user_id != user.uid:
        raise HTTPException(status_code=404, detail="Vault note not found")
    store.delete_object(note.s3_key)
    uow.vault.delete(note)
    await uow.commit()
    return {"deleted": True}
