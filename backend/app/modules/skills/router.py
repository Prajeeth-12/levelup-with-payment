from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.core.database import UnitOfWork, get_uow
from app.core.events import DomainEventBus, SubskillToggledEvent
from app.core.security import AuthUser, get_current_user
from app.domain.enums import PriorityLevel
from app.domain.models import ActivityLog, Subskill, UserSkill
from app.domain.rules import recalculate_skill_progress, slugify

router = APIRouter(prefix="/api/v1/skills", tags=["Skills"])


class SkillCreateIn(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    category: str = "General"
    priority: PriorityLevel = PriorityLevel.MEDIUM
    notes: str = ""
    subskills: List[str] = Field(default_factory=list)


class SubskillToggleIn(BaseModel):
    is_done: bool


def _serialize_user_skill(us: UserSkill) -> dict:
    return {
        "id": us.id,
        "skill_id": us.skill_id,
        "name": us.skill.name if us.skill else "",
        "title": us.skill.name if us.skill else "",
        "priority": us.priority.value,
        "status": us.status.value,
        "progress": us.progress,
        "notes": us.notes,
        "subskills": [
            {"id": s.id, "title": s.title, "is_done": s.is_done, "done": s.is_done, "order_idx": s.order_idx}
            for s in (us.subskills or [])
        ],
    }


@router.get("")
async def list_skills(
    user: AuthUser = Depends(get_current_user),
    uow: UnitOfWork = Depends(get_uow),
):
    return [_serialize_user_skill(us) for us in uow.skills.list_with_details(user.uid)]


@router.post("", status_code=201)
async def create_skill(
    body: SkillCreateIn,
    user: AuthUser = Depends(get_current_user),
    uow: UnitOfWork = Depends(get_uow),
):
    uow.users.ensure_user(user.uid, email=user.email)
    skill = uow.skills.get_or_create_skill(slugify(body.name), body.name.strip(), body.category)
    existing = uow.skills.get_user_skill_by_skill_id(user.uid, skill.id)
    if existing:
        raise HTTPException(status_code=409, detail="Skill already tracked by user")

    us = UserSkill(user_id=user.uid, skill_id=skill.id, priority=body.priority, notes=body.notes)
    for idx, title in enumerate(body.subskills):
        if title.strip():
            us.subskills.append(Subskill(title=title.strip(), order_idx=idx))
    uow.skills.add(us)
    await uow.commit()
    uow.session.refresh(us)
    return _serialize_user_skill(us)


@router.patch("/{user_skill_id}/subskills/{subskill_id}")
async def toggle_subskill(
    user_skill_id: str,
    subskill_id: str,
    body: SubskillToggleIn,
    user: AuthUser = Depends(get_current_user),
    uow: UnitOfWork = Depends(get_uow),
):
    us = await uow.skills.get(user_skill_id)
    if not us or us.user_id != user.uid:
        raise HTTPException(status_code=404, detail="Skill not found")

    sub = next((s for s in us.subskills if s.id == subskill_id), None)
    if not sub:
        raise HTTPException(status_code=404, detail="Subskill not found")

    sub.is_done = body.is_done
    pct = recalculate_skill_progress(us)

    bus = DomainEventBus()
    bus.subscribe(
        SubskillToggledEvent,
        lambda evt: uow.activities.add(
            ActivityLog(user_id=evt.user_id, event_type="SUBSKILL_TOGGLED", payload={"progress": evt.progress})
        ),
    )
    bus.publish(SubskillToggledEvent(user_id=user.uid, user_skill_id=us.id, progress=pct))
    await uow.commit()
    return _serialize_user_skill(us)


@router.delete("/{user_skill_id}")
async def delete_skill(
    user_skill_id: str,
    user: AuthUser = Depends(get_current_user),
    uow: UnitOfWork = Depends(get_uow),
):
    us = await uow.skills.get(user_skill_id)
    if not us or us.user_id != user.uid:
        raise HTTPException(status_code=404, detail="Skill not found")
    uow.skills.delete(us)
    await uow.commit()
    return {"deleted": True}
