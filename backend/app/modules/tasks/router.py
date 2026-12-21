from datetime import datetime, timezone
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator

from app.core.database import UnitOfWork, get_uow
from app.core.events import DomainEventBus, TaskCompletedEvent
from app.core.security import AuthUser, get_current_user
from app.domain.enums import PriorityLevel, TaskStatus
from app.domain.models import ActivityLog, Task

router = APIRouter(prefix="/api/v1/tasks", tags=["Tasks"])


def _normalize_task_status(v):
    if v == "NOT_STARTED":
        return TaskStatus.TODO
    return v


class TaskCreateIn(BaseModel):
    title: str = Field(..., min_length=1, max_length=200)
    notes: str = ""
    priority: PriorityLevel = PriorityLevel.MEDIUM
    status: TaskStatus = TaskStatus.TODO
    deadline: Optional[str] = None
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
    user_skill_id: Optional[str] = None
    skillId: Optional[str] = None

    @field_validator("status", mode="before")
    @classmethod
    def coerce_status(cls, v):
        return _normalize_task_status(v)


def _serialize_task(t: Task) -> dict:
    return {
        "id": t.id,
        "title": t.title,
        "notes": t.notes,
        "priority": t.priority.value,
        "status": t.status.value,
        "deadline": t.deadline or "",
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
    return [_serialize_task(t) for t in uow.tasks.list_by_user(user.uid)]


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
        user_skill_id=skill_ref or None,
        goal_id=body.goal_id,
        phase_id=body.phase_id,
        completed_at=datetime.now(timezone.utc) if body.status == TaskStatus.COMPLETED else None,
    )
    uow.tasks.add(task)
    await uow.commit()
    return _serialize_task(task)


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

    prev_status = task.status
    for field in ("title", "notes", "priority", "deadline"):
        val = getattr(body, field)
        if val is not None:
            setattr(task, field, val)
    if body.user_skill_id is not None or body.skillId is not None:
        raw_sid = body.user_skill_id if body.user_skill_id is not None else body.skillId
        task.user_skill_id = raw_sid or None

    if body.status is not None:
        task.status = body.status
        if body.status == TaskStatus.COMPLETED and prev_status != TaskStatus.COMPLETED:
            task.completed_at = datetime.now(timezone.utc)
            bus = DomainEventBus()
            bus.subscribe(
                TaskCompletedEvent,
                lambda evt: uow.activities.add(
                    ActivityLog(user_id=evt.user_id, event_type="TASK_COMPLETED", payload={"task_id": evt.task_id})
                ),
            )
            bus.publish(TaskCompletedEvent(user_id=user.uid, task_id=task.id, user_skill_id=task.user_skill_id))
        elif body.status != TaskStatus.COMPLETED:
            task.completed_at = None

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
