from datetime import datetime, timezone
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator

from app.core.database import UnitOfWork, get_uow
from app.core.events import DomainEventBus, TaskCompletedEvent
from app.core.security import AuthUser, get_current_user
from app.domain.enums import PriorityLevel, TaskStatus
from app.domain.models import ActivityLog, Task
from app.domain.rules import slugify

router = APIRouter(prefix="/api/v1/tasks", tags=["Tasks"])


def _normalize_task_status(v):
    if v == "NOT_STARTED":
        return TaskStatus.TODO
    return v


def _build_study_folder(title: str, task_id: str) -> str:
    slug = slugify(title)[:48] or "topic"
    return f"Study/{slug}-{task_id[:6]}"


class TaskCreateIn(BaseModel):
    title: str = Field(..., min_length=1, max_length=200)
    notes: str = ""
    priority: PriorityLevel = PriorityLevel.MEDIUM
    status: TaskStatus = TaskStatus.TODO
    deadline: Optional[str] = None
    estimated_minutes: Optional[int] = Field(default=None, ge=5, le=1440)
    vault_folder: Optional[str] = Field(default=None, max_length=200)
    user_skill_id: Optional[str] = None
    skillId: Optional[str] = None
    goal_id: Optional[str] = None
    phase_id: Optional[str] = None

    @field_validator("status", mode="before")
    @classmethod
    def coerce_status(cls, v):
        return _normalize_task_status(v)


class TaskUpdateIn(BaseModel):
    title: Optional[str] = None
    notes: Optional[str] = None
    priority: Optional[PriorityLevel] = None
    status: Optional[TaskStatus] = None
    deadline: Optional[str] = None
    estimated_minutes: Optional[int] = Field(default=None, ge=5, le=1440)
    vault_folder: Optional[str] = Field(default=None, max_length=200)
    user_skill_id: Optional[str] = None
    skillId: Optional[str] = None

    @field_validator("status", mode="before")
    @classmethod
    def coerce_status(cls, v):
        return _normalize_task_status(v)


def _serialize_task(t: Task, note_count: int = 0) -> dict:
    return {
        "id": t.id,
        "title": t.title,
        "notes": t.notes,
        "priority": t.priority.value,
        "status": t.status.value,
        "deadline": t.deadline or "",
        "estimated_minutes": t.estimated_minutes,
        "vault_folder": t.vault_folder or "",
        "note_count": note_count,
        "user_skill_id": t.user_skill_id,
        "skillId": t.user_skill_id or "",
        "goal_id": t.goal_id,
        "phase_id": t.phase_id,
        "completed_at": t.completed_at.isoformat() if t.completed_at else None,
    }


@router.get("")
async def list_tasks(
    user: AuthUser = Depends(get_current_user),
    uow: UnitOfWork = Depends(get_uow),
):
    tasks = uow.tasks.list_by_user(user.uid)
    notes = uow.vault.list_by_user(user.uid)
    counts: dict[str, int] = {}
    for n in notes:
        if n.task_id:
            counts[n.task_id] = counts.get(n.task_id, 0) + 1
        else:
            for t in tasks:
                if t.vault_folder and n.file_path.startswith(f"{t.vault_folder}/"):
                    counts[t.id] = counts.get(t.id, 0) + 1
                    break
    return [_serialize_task(t, counts.get(t.id, 0)) for t in tasks]


@router.post("", status_code=201)
async def create_task(
    body: TaskCreateIn,
    user: AuthUser = Depends(get_current_user),
    uow: UnitOfWork = Depends(get_uow),
):
    uow.users.ensure_user(user.uid, email=user.email)
    skill_ref = body.user_skill_id if body.user_skill_id is not None else body.skillId
    task = Task(
        user_id=user.uid,
        title=body.title.strip(),
        notes=body.notes,
        priority=body.priority,
        status=body.status,
        deadline=body.deadline,
        estimated_minutes=body.estimated_minutes,
        vault_folder=body.vault_folder.strip("/") if body.vault_folder else None,
        user_skill_id=skill_ref or None,
        goal_id=body.goal_id,
        phase_id=body.phase_id,
        completed_at=datetime.now(timezone.utc) if body.status == TaskStatus.COMPLETED else None,
    )
    uow.tasks.add(task)
    uow.session.flush()
    if not task.vault_folder:
        task.vault_folder = _build_study_folder(task.title, task.id)
    await uow.commit()
    return _serialize_task(task)


def apply_task_status(uow: UnitOfWork, user_id: str, task: Task, new_status: TaskStatus) -> None:
    """Apply a TaskStatus transition consistently, setting completed_at and emitting ActivityLog."""
    prev_status = task.status
    task.status = new_status
    if new_status == TaskStatus.COMPLETED and prev_status != TaskStatus.COMPLETED:
        task.completed_at = datetime.now(timezone.utc)
        bus = DomainEventBus()
        bus.subscribe(
            TaskCompletedEvent,
            lambda evt: uow.activities.add(
                ActivityLog(user_id=evt.user_id, event_type="TASK_COMPLETED", payload={"task_id": evt.task_id})
            ),
        )
        bus.publish(TaskCompletedEvent(user_id=user_id, task_id=task.id, user_skill_id=task.user_skill_id))
    elif new_status != TaskStatus.COMPLETED:
        task.completed_at = None


@router.patch("/{task_id}")
async def update_task(
    task_id: str,
    body: TaskUpdateIn,
    user: AuthUser = Depends(get_current_user),
    uow: UnitOfWork = Depends(get_uow),
):
    task = await uow.tasks.get(task_id)
    if not task or task.user_id != user.uid:
        raise HTTPException(status_code=404, detail="Task not found")

    for field in ("title", "notes", "priority", "deadline", "estimated_minutes", "vault_folder"):
        val = getattr(body, field)
        if val is not None:
            setattr(task, field, val.strip("/") if field == "vault_folder" and isinstance(val, str) else val)
    if body.user_skill_id is not None or body.skillId is not None:
        raw_sid = body.user_skill_id if body.user_skill_id is not None else body.skillId
        task.user_skill_id = raw_sid or None

    if body.status is not None:
        apply_task_status(uow, user.uid, task, body.status)

    await uow.commit()
    return _serialize_task(task)


@router.delete("/{task_id}")
async def delete_task(
    task_id: str,
    user: AuthUser = Depends(get_current_user),
    uow: UnitOfWork = Depends(get_uow),
):
    task = await uow.tasks.get(task_id)
    if not task or task.user_id != user.uid:
        raise HTTPException(status_code=404, detail="Task not found")
    uow.tasks.delete(task)
    await uow.commit()
    return {"deleted": True}
