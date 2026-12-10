from typing import Optional
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.core.database import UnitOfWork, get_uow
from app.core.security import AuthUser, get_current_user
from app.domain.enums import GoalStatus
from app.domain.models import Goal

router = APIRouter(prefix="/api/v1/goals", tags=["Goals"])


class GoalCreateIn(BaseModel):
    title: str = Field(..., min_length=1, max_length=200)
    target_role: str = ""
    target_date: Optional[str] = None


class GoalUpdateIn(BaseModel):
    title: Optional[str] = None
    target_role: Optional[str] = None
    status: Optional[GoalStatus] = None
    target_date: Optional[str] = None


def _serialize_goal(g: Goal) -> dict:
    return {
        "id": g.id,
        "title": g.title,
        "target_role": g.target_role,
        "status": g.status.value,
        "target_date": g.target_date,
    }


@router.get("")
async def list_goals(user: AuthUser = Depends(get_current_user), uow: UnitOfWork = Depends(get_uow)):
    return [_serialize_goal(g) for g in uow.goals.list_by_user(user.uid)]


@router.post("", status_code=201)
async def create_goal(
    body: GoalCreateIn,
    user: AuthUser = Depends(get_current_user),
    uow: UnitOfWork = Depends(get_uow),
):
    uow.users.ensure_user(user.uid, email=user.email)
    goal = Goal(
        user_id=user.uid,
        title=body.title.strip(),
        target_role=body.target_role.strip(),
        target_date=body.target_date,
    )
    uow.goals.add(goal)
    await uow.commit()
    return _serialize_goal(goal)


@router.patch("/{goal_id}")
async def update_goal(
    goal_id: str,
    body: GoalUpdateIn,
    user: AuthUser = Depends(get_current_user),
    uow: UnitOfWork = Depends(get_uow),
):
    goal = await uow.goals.get(goal_id)
    if not goal or goal.user_id != user.uid:
        raise HTTPException(status_code=404, detail="Goal not found")
    for field in ("title", "target_role", "status", "target_date"):
        val = getattr(body, field)
        if val is not None:
            setattr(goal, field, val)
    await uow.commit()
    return _serialize_goal(goal)


@router.delete("/{goal_id}")
async def delete_goal(
    goal_id: str,
    user: AuthUser = Depends(get_current_user),
    uow: UnitOfWork = Depends(get_uow),
):
    goal = await uow.goals.get(goal_id)
    if not goal or goal.user_id != user.uid:
        raise HTTPException(status_code=404, detail="Goal not found")
    uow.goals.delete(goal)
    await uow.commit()
    return {"deleted": True}
