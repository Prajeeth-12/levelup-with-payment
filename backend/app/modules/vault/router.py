import io
import json
import re
import uuid
import zipfile
from typing import List, Optional
from fastapi import APIRouter, Depends, File, HTTPException, Query, Response, UploadFile
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field, field_validator

from app.adapters.storage.blob_store import BlobStore, get_blob_store
from app.core.database import UnitOfWork, get_uow
from app.core.security import AuthUser, get_current_user
from app.domain.enums import PriorityLevel
from app.domain.markdown_parser import normalize_source_url
from app.domain.models import Task, VaultNote
from app.modules.graph.builder import GraphBuilder
from app.modules.vault.use_cases import SyncFileInput, SyncVaultUseCase
from app.services.llm_client import ask_ai

router = APIRouter(prefix="/api/v1/vault", tags=["Knowledge Vault"])


class VaultFileIn(BaseModel):
    file_path: str = Field(..., min_length=1, max_length=300)
    content: str = ""
    task_id: Optional[str] = None
    source_url: Optional[str] = Field(default=None, max_length=500)

    @field_validator("source_url", mode="before")
    @classmethod
    def validate_source_url(cls, v):
        if v is None:
            return None
        if isinstance(v, str) and not v.strip():
            return ""
        return normalize_source_url(v, strict=True)


class VaultSyncIn(BaseModel):
    files: List[VaultFileIn] = Field(default_factory=list)
    prune: bool = False


def _serialize_note_summary(note: VaultNote) -> dict:
    return {
        "id": note.id,
        "file_path": note.file_path,
        "title": note.title,
        "s3_key": note.s3_key,
        "source_url": note.source_url,
        "user_skill_id": note.user_skill_id,
        "task_id": note.task_id,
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
    skills = uow.skills.list_with_details(user.uid)
    roadmaps = uow.roadmaps.list_with_phases(user.uid)
    tasks = uow.tasks.list_by_user(user.uid)
    active_rm = next((r for r in roadmaps if r.is_active), None)

    asset_re = re.compile(r"/api/v1/vault/assets/([a-zA-Z0-9._-]+)/([a-zA-Z0-9._-]+)")
    seen_assets: set[str] = set()

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        for note in notes:
            raw = store.get_object(note.s3_key)
            text_data = raw.decode("utf-8") if raw is not None else f"# {note.title}\n\n{note.content_excerpt}\n"
            zf.writestr(note.file_path, text_data)
            for owner_uid, fname in asset_re.findall(text_data):
                if owner_uid == user.uid and fname not in seen_assets:
                    asset_bytes = store.get_object(f"vault/{owner_uid}/assets/{fname}")
                    if asset_bytes is not None:
                        zf.writestr(f"assets/{fname}", asset_bytes)
                        seen_assets.add(fname)

        if active_rm:
            lines = [f"# {active_rm.title}", ""]
            for p in active_rm.phases or []:
                mark = "x" if p.status.value == "COMPLETED" else " "
                lines.append(f"- [{mark}] {p.title} ({p.estimated_hours}h)")
            zf.writestr("LevelUP/Active_Roadmap.md", "\n".join(lines) + "\n")

        summary_lines = ["# Skills & Study Tasks", "", "## Tracked Skills"]
        for us in skills:
            sname = us.skill.name if us.skill else us.id
            summary_lines.append(f"- **{sname}** — {us.progress}% ({us.status.value})")
        summary_lines.extend(["", "## Study Tasks"])
        for t in tasks:
            mark = "x" if t.status.value == "COMPLETED" else " "
            etd = f" ({t.estimated_minutes}m)" if t.estimated_minutes else ""
            folder = f" -> `{t.vault_folder}`" if t.vault_folder else ""
            summary_lines.append(f"- [{mark}] {t.title}{etd}{folder}")
        zf.writestr("LevelUP/Skills_And_Tasks.md", "\n".join(summary_lines) + "\n")

        graph_payload = GraphBuilder.build(skills=skills, roadmaps=roadmaps, notes=notes, tasks=tasks, mode="all")
        zf.writestr("LevelUP/knowledge-graph.json", json.dumps(graph_payload, indent=2))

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


@router.post("/notes/{note_id}/link-related")
async def link_related_notes(
    note_id: str,
    user: AuthUser = Depends(get_current_user),
    uow: UnitOfWork = Depends(get_uow),
    store: BlobStore = Depends(get_blob_store),
):
    note = await uow.vault.get(note_id)
    if not note or note.user_id != user.uid:
        raise HTTPException(status_code=404, detail="Vault note not found")

    raw_bytes = store.get_object(note.s3_key)
    content = raw_bytes.decode("utf-8") if raw_bytes is not None else (note.content_excerpt or "")
    already_linked = {lk.target_title.lower() for lk in (note.outgoing_links or [])}
    candidates = [
        n for n in uow.vault.list_by_user(user.uid)
        if n.id != note.id and n.title.lower() not in already_linked
    ]
    if not candidates:
        return {"added_links": [], "note": _serialize_note_summary(note)}

    source_tokens = set(re.findall(r"[a-z0-9]{3,}", f"{note.title} {' '.join(note.tags_json or [])} {content}".lower()))
    scored = []
    for cand in candidates:
        cand_tokens = set(re.findall(r"[a-z0-9]{3,}", f"{cand.title} {' '.join(cand.tags_json or [])} {cand.content_excerpt}".lower()))
        overlap = len(source_tokens & cand_tokens)
        if cand.task_id and cand.task_id == note.task_id:
            overlap += 1
        if overlap > 0:
            scored.append((overlap, cand.title))
    scored.sort(key=lambda x: x[0], reverse=True)
    fallback_titles = [t for _, t in scored[:3]]

    cand_map = {c.title.lower(): c.title for c in candidates}
    ai_res = await ask_ai(
        system_prompt=(
            "Select up to 3 existing note titles that conceptually relate to the source study note. "
            "Return JSON strictly as {\"titles\": [\"...\"]} using ONLY exact strings from candidate_titles."
        ),
        payload={
            "source_title": note.title,
            "source_content": content[:2000],
            "candidate_titles": [c.title for c in candidates[:40]],
        },
        fallback={"titles": fallback_titles},
        use_fast=True,
    )
    picked = []
    for raw_t in (ai_res.get("titles") if isinstance(ai_res, dict) else []) or []:
        canon = cand_map.get(str(raw_t).strip().lower())
        if canon and canon not in picked:
            picked.append(canon)
    picked = picked[:3]

    if not picked:
        return {"added_links": [], "note": _serialize_note_summary(note)}

    link_lines = "\n".join(f"- [[{t}]]" for t in picked)
    if re.search(r"^##\s+Related\b", content, re.MULTILINE):
        updated_content = f"{content.rstrip()}\n{link_lines}\n"
    else:
        updated_content = f"{content.rstrip()}\n\n## Related\n{link_lines}\n"

    use_case = SyncVaultUseCase(uow, store)
    await use_case.execute(
        user.uid,
        [SyncFileInput(file_path=note.file_path, content=updated_content, task_id=note.task_id)],
        prune=False,
    )
    saved = uow.vault.get_by_path(user.uid, note.file_path)
    return {
        "added_links": picked,
        "note": _serialize_note_summary(saved) if saved else _serialize_note_summary(note),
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
        [SyncFileInput(file_path=body.file_path, content=body.content, task_id=body.task_id, source_url=body.source_url)],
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
        [SyncFileInput(file_path=f.file_path, content=f.content, task_id=f.task_id, source_url=f.source_url) for f in body.files],
        prune=body.prune,
    )


_ALLOWED_IMAGE_EXT = {
    "image/png": (".png", "image/png"),
    "image/jpeg": (".jpg", "image/jpeg"),
    "image/jpg": (".jpg", "image/jpeg"),
    "image/webp": (".webp", "image/webp"),
    "image/gif": (".gif", "image/gif"),
}
_SAFE_ASSET_NAME = re.compile(r"^[a-zA-Z0-9._-]+$")
MAX_ASSET_BYTES = 5 * 1024 * 1024


@router.post("/assets", status_code=201)
async def upload_vault_asset(
    file: UploadFile = File(...),
    user: AuthUser = Depends(get_current_user),
    store: BlobStore = Depends(get_blob_store),
):
    content_type = (file.content_type or "").lower()
    if content_type not in _ALLOWED_IMAGE_EXT:
        raise HTTPException(status_code=400, detail="Only PNG, JPEG, WEBP, or GIF images are supported")

    raw = await file.read()
    if not raw or len(raw) > MAX_ASSET_BYTES:
        raise HTTPException(status_code=400, detail="Image must be non-empty and under 5 MB")

    ext, mime = _ALLOWED_IMAGE_EXT[content_type]
    filename = f"{uuid.uuid4().hex}{ext}"
    s3_key = f"vault/{user.uid}/assets/{filename}"
    store.put_object(s3_key, raw)

    url = f"/api/v1/vault/assets/{user.uid}/{filename}"
    alt = re.sub(r"[^a-zA-Z0-9_-]+", "-", (file.filename or "diagram").rsplit(".", 1)[0]).strip("-") or "diagram"
    return {"url": url, "markdown": f"![{alt}]({url})", "mime": mime, "size": len(raw)}


@router.get("/assets/{owner_uid}/{filename}")
async def get_vault_asset(
    owner_uid: str,
    filename: str,
    store: BlobStore = Depends(get_blob_store),
):
    if not _SAFE_ASSET_NAME.match(owner_uid) or not _SAFE_ASSET_NAME.match(filename):
        raise HTTPException(status_code=400, detail="Invalid asset path")

    raw = store.get_object(f"vault/{owner_uid}/assets/{filename}")
    if raw is None:
        raise HTTPException(status_code=404, detail="Asset not found")

    ext = filename.rsplit(".", 1)[-1].lower()
    mime = {
        "png": "image/png",
        "jpg": "image/jpeg",
        "jpeg": "image/jpeg",
        "webp": "image/webp",
        "gif": "image/gif",
    }.get(ext, "application/octet-stream")
    return Response(content=raw, media_type=mime, headers={"Cache-Control": "public, max-age=31536000"})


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
