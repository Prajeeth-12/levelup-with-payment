import contextvars
import json
import os
from datetime import datetime, timezone
from typing import Optional

from mcp.server.mcpserver import MCPServer
from mcp.server.transport_security import TransportSecuritySettings
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import select
from starlette.responses import JSONResponse

import app.adapters.storage.blob_store as blob_mod
import app.core.database as db_core
from app.core.config import settings
from app.core.database import UnitOfWork
from app.domain.enums import PriorityLevel, TaskStatus
from app.domain.models import McpApiKey, Task
from app.domain.rules import slugify
from app.modules.graph.builder import GraphBuilder
from app.modules.mcp.router import hash_mcp_token
from app.modules.tasks.router import apply_task_status
from app.modules.vault.use_cases import SyncFileInput, SyncVaultUseCase

_mcp_user_id: contextvars.ContextVar[Optional[str]] = contextvars.ContextVar("mcp_user_id", default=None)

mcp_server = MCPServer(
    "levelup_mcp",
    instructions=(
        "Access the user's LevelUP Cloud Knowledge Vault, Study Folders, Kanban Tasks, and Knowledge Graph. "
        "Prefer reading relevant notes before answering questions about stored topics."
    ),
)


def _active_user_id() -> str:
    uid = _mcp_user_id.get() or os.getenv("LEVELUP_MCP_USER_ID")
    if uid:
        return uid
    if settings.is_auth_bypassed:
        return settings.DEV_BYPASS_UID
    raise PermissionError("Missing authenticated MCP user context")


async def _resolve_bearer_user_id(auth_header: Optional[str]) -> Optional[str]:
    if auth_header and auth_header.startswith("Bearer "):
        token = auth_header.split(" ", 1)[1].strip()
        if token.startswith("lup_mcp_"):
            digest = hash_mcp_token(token)
            async with UnitOfWork(db_core.SessionLocal) as uow:
                row = uow.session.execute(
                    select(McpApiKey).where(McpApiKey.key_hash == digest)
                ).scalar_one_or_none()
                if row:
                    row.last_used_at = datetime.now(timezone.utc)
                    await uow.commit()
                    return row.user_id
            return None
        if settings.is_auth_bypassed and token == "dev-bypass-token":
            return settings.DEV_BYPASS_UID
        return None
    return None


class ListNotesInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    folder: str = Field(default="", description="Optional folder prefix filter, e.g. 'Study/'")
    limit: int = Field(default=30, ge=1, le=100, description="Max notes to return")


class SearchNotesInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    query: str = Field(..., min_length=1, max_length=200, description="Keyword or concept to search in Vault notes")
    limit: int = Field(default=10, ge=1, le=30, description="Max matching notes to return")


class ReadNoteInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    file_path_or_title: str = Field(..., min_length=1, max_length=300, description="Exact file_path or note title")


class SaveNoteInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    file_path: str = Field(..., min_length=1, max_length=300, description="Vault path ending in .md, e.g. Study/redis-60m/notes.md")
    content: str = Field(..., description="Full Markdown content (supports YAML frontmatter and [[WikiLinks]])")
    source_url: Optional[str] = Field(default=None, max_length=500, description="Optional reference URL (YouTube, documentation, LeetCode problem) clipped with the note")

    @field_validator("source_url", mode="before")
    @classmethod
    def validate_source_url(cls, v):
        if v is None:
            return None
        if isinstance(v, str) and not v.strip():
            return ""
        from app.domain.markdown_parser import normalize_source_url
        return normalize_source_url(v, strict=True)


class ListTasksInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    status: str = Field(default="", description="Optional filter: TODO, IN_PROGRESS, or COMPLETED")


class CreateTaskInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    title: str = Field(..., min_length=1, max_length=200, description="Study or Kanban task title")
    estimated_minutes: Optional[int] = Field(default=None, ge=5, le=1440, description="Estimated study duration (ETD) in minutes")
    deadline: Optional[str] = Field(default=None, description="Optional ISO date/datetime deadline")
    priority: PriorityLevel = Field(default=PriorityLevel.MEDIUM, description="Priority: HIGH, MEDIUM, or LOW")


class UpdateTaskStatusInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    task_id_or_title: str = Field(..., min_length=1, max_length=200, description="Task UUID or task title to update")
    status: TaskStatus = Field(..., description="Target status: TODO, IN_PROGRESS, or COMPLETED")

    @field_validator("status", mode="before")
    @classmethod
    def coerce_status(cls, v):
        if isinstance(v, str) and v.strip().upper() == "NOT_STARTED":
            return TaskStatus.TODO
        return v


class GetGraphInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    mode: str = Field(default="all", pattern="^(all|skills|vault)$", description="Graph slice: all, skills, or vault")


@mcp_server.tool(
    name="levelup_list_notes",
    annotations={"title": "List Vault Notes", "readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False},
)
async def levelup_list_notes(params: ListNotesInput) -> str:
    """List Markdown notes in the user's LevelUP Cloud Vault, optionally filtered by folder."""
    uid = _active_user_id()
    async with UnitOfWork(db_core.SessionLocal) as uow:
        notes = uow.vault.list_by_user(uid)
        prefix = params.folder.strip().lstrip("/")
        if prefix:
            notes = [n for n in notes if n.file_path.startswith(prefix)]
        data = [
            {
                "id": n.id,
                "title": n.title,
                "file_path": n.file_path,
                "source_url": n.source_url,
                "task_id": n.task_id,
                "tags": n.tags_json or [],
                "excerpt": n.content_excerpt[:160],
            }
            for n in notes[: params.limit]
        ]
        return json.dumps({"count": len(data), "notes": data}, indent=2)


@mcp_server.tool(
    name="levelup_search_notes",
    annotations={"title": "Search Vault Notes", "readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False},
)
async def levelup_search_notes(params: SearchNotesInput) -> str:
    """Search the user's Cloud Vault notes by title or excerpt keywords."""
    uid = _active_user_id()
    async with UnitOfWork(db_core.SessionLocal) as uow:
        matches = uow.vault.search(uid, params.query, limit=params.limit)
        return json.dumps({
            "query": params.query,
            "matches": [
                {"id": n.id, "title": n.title, "file_path": n.file_path, "source_url": n.source_url, "tags": n.tags_json or [], "excerpt": n.content_excerpt}
                for n in matches
            ],
        }, indent=2)


@mcp_server.tool(
    name="levelup_read_note",
    annotations={"title": "Read Full Vault Note", "readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False},
)
async def levelup_read_note(params: ReadNoteInput) -> str:
    """Read the full Markdown body and backlinks of a Cloud Vault note by path or title."""
    uid = _active_user_id()
    store = blob_mod.get_blob_store()
    async with UnitOfWork(db_core.SessionLocal) as uow:
        note = uow.vault.get_by_path(uid, params.file_path_or_title.lstrip("/"))
        if not note:
            matches = uow.vault.search(uid, params.file_path_or_title, limit=1)
            note = matches[0] if matches else None
        if not note:
            return json.dumps({"error": f"No note found matching '{params.file_path_or_title}'. Try levelup_list_notes first."})
        raw = store.get_object(note.s3_key)
        content = raw.decode("utf-8") if raw is not None else note.content_excerpt
        backlinks = uow.vault.list_backlinks(uid, note.id)
        return json.dumps({
            "id": note.id,
            "title": note.title,
            "file_path": note.file_path,
            "source_url": note.source_url,
            "task_id": note.task_id,
            "tags": note.tags_json or [],
            "backlinks": [{"title": b.title, "file_path": b.file_path} for b in backlinks],
            "content": content,
        }, indent=2)


@mcp_server.tool(
    name="levelup_save_note",
    annotations={"title": "Save Markdown Vault Note", "readOnlyHint": False, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False},
)
async def levelup_save_note(params: SaveNoteInput) -> str:
    """Create or update a Markdown note in Cloud Vault and auto-resolve [[WikiLinks]] and task folders."""
    uid = _active_user_id()
    store = blob_mod.get_blob_store()
    path = params.file_path.lstrip("/")
    if not path.lower().endswith(".md"):
        path += ".md"
    async with UnitOfWork(db_core.SessionLocal) as uow:
        res = await SyncVaultUseCase(uow, store).execute(
            uid,
            [SyncFileInput(file_path=path, content=params.content, source_url=params.source_url)],
            prune=False,
        )
        saved = uow.vault.get_by_path(uid, path)
        return json.dumps({
            "sync": res,
            "note": (
                {"id": saved.id, "title": saved.title, "file_path": saved.file_path, "source_url": saved.source_url, "task_id": saved.task_id}
                if saved
                else None
            ),
        }, indent=2)


@mcp_server.tool(
    name="levelup_list_tasks",
    annotations={"title": "List Study Tasks", "readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False},
)
async def levelup_list_tasks(params: ListTasksInput) -> str:
    """List the learner's Kanban & study tasks including estimated duration (ETD) and study folder path."""
    uid = _active_user_id()
    async with UnitOfWork(db_core.SessionLocal) as uow:
        tasks = uow.tasks.list_by_user(uid)
        if params.status:
            want = params.status.upper()
            tasks = [t for t in tasks if t.status.value == want]
        return json.dumps({
            "tasks": [
                {
                    "id": t.id,
                    "title": t.title,
                    "status": t.status.value,
                    "priority": t.priority.value,
                    "estimated_minutes": t.estimated_minutes,
                    "deadline": t.deadline or "",
                    "vault_folder": t.vault_folder or "",
                }
                for t in tasks
            ]
        }, indent=2)


@mcp_server.tool(
    name="levelup_create_task",
    annotations={"title": "Create Study Task & Folder", "readOnlyHint": False, "destructiveHint": False, "idempotentHint": False, "openWorldHint": False},
)
async def levelup_create_task(params: CreateTaskInput) -> str:
    """Create a planned study task with optional ETD minutes and an automatic Vault study folder."""
    uid = _active_user_id()
    async with UnitOfWork(db_core.SessionLocal) as uow:
        uow.users.ensure_user(uid)
        task = Task(
            user_id=uid,
            title=params.title,
            priority=params.priority,
            estimated_minutes=params.estimated_minutes,
            deadline=params.deadline,
        )
        uow.tasks.add(task)
        uow.session.flush()
        task.vault_folder = f"Study/{slugify(task.title)[:48] or 'topic'}-{task.id[:6]}"
        await uow.commit()
        return json.dumps({
            "id": task.id,
            "title": task.title,
            "estimated_minutes": task.estimated_minutes,
            "deadline": task.deadline or "",
            "vault_folder": task.vault_folder,
        }, indent=2)


@mcp_server.tool(
    name="levelup_update_task_status",
    annotations={"title": "Update Study Task Status", "readOnlyHint": False, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False},
)
async def levelup_update_task_status(params: UpdateTaskStatusInput) -> str:
    """Move or check off a study task (TODO, IN_PROGRESS, or COMPLETED) by ID or title."""
    uid = _active_user_id()
    needle = params.task_id_or_title.strip()
    async with UnitOfWork(db_core.SessionLocal) as uow:
        tasks = uow.tasks.list_by_user(uid)
        task = next((t for t in tasks if t.id == needle), None)
        if not task:
            low = needle.lower()
            task = next((t for t in tasks if (t.title or "").lower() == low), None)
        if not task:
            partials = [t for t in tasks if low in (t.title or "").lower()]
            if len(partials) == 1:
                task = partials[0]
            elif len(partials) > 1:
                return json.dumps({"error": "Multiple tasks match that title. Pass the exact task id.", "matches": [{"id": t.id, "title": t.title} for t in partials[:5]]})
        if not task:
            return json.dumps({"error": f"No task found matching '{needle}'. Call levelup_list_tasks first."})

        apply_task_status(uow, uid, task, params.status)
        await uow.commit()
        return json.dumps({
            "id": task.id,
            "title": task.title,
            "status": task.status.value,
            "completed_at": task.completed_at.isoformat() if task.completed_at else None,
        }, indent=2)


@mcp_server.tool(
    name="levelup_get_graph",
    annotations={"title": "Get Knowledge Graph", "readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False},
)
async def levelup_get_graph(params: GetGraphInput) -> str:
    """Fetch Knowledge Graph nodes (skills, roadmaps, study tasks, vault notes) and edges."""
    uid = _active_user_id()
    async with UnitOfWork(db_core.SessionLocal) as uow:
        skills = uow.skills.list_with_details(uid) if params.mode in ("all", "skills") else []
        roadmaps = uow.roadmaps.list_with_phases(uid) if params.mode in ("all", "skills") else []
        notes = uow.vault.list_by_user(uid) if params.mode in ("all", "vault") else []
        tasks = uow.tasks.list_by_user(uid) if params.mode in ("all", "vault") else []
        graph = GraphBuilder.build(skills=skills, roadmaps=roadmaps, notes=notes, tasks=tasks, mode=params.mode)
        return json.dumps(graph, indent=2)


def create_mcp_asgi_app():
    """Build a stateless Streamable HTTP MCP ASGI app guarded by Bearer token auth."""
    inner_app = mcp_server.streamable_http_app(
        streamable_http_path="/mcp",
        stateless_http=True,
        json_response=True,
        transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False),
    )

    async def auth_wrapped_mcp(scope, receive, send):
        if scope["type"] != "http" or scope.get("path") != "/mcp":
            await inner_app(scope, receive, send)
            return

        headers = {k.decode("latin1").lower(): v.decode("latin1") for k, v in scope.get("headers", [])}
        uid = await _resolve_bearer_user_id(headers.get("authorization"))
        if not uid:
            proto = (
                headers.get("x-forwarded-proto")
                or headers.get("cloudfront-forwarded-proto")
                or scope.get("scheme")
                or "http"
            ).split(",")[0].strip()
            host = (headers.get("x-forwarded-host") or headers.get("host") or "127.0.0.1:8000").split(",")[0].strip()
            meta_url = f"{proto}://{host}/.well-known/oauth-protected-resource"
            resp = JSONResponse(
                {"detail": "Valid MCP Bearer token required"},
                status_code=401,
                headers={"WWW-Authenticate": f'Bearer resource_metadata="{meta_url}", scope="mcp:tools"'},
            )
            await resp(scope, receive, send)
            return

        token_ctx = _mcp_user_id.set(uid)
        try:
            await inner_app(scope, receive, send)
        finally:
            _mcp_user_id.reset(token_ctx)

    return auth_wrapped_mcp


if __name__ == "__main__":
    mcp_server.run()
