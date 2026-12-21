from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.core.database import UnitOfWork, get_uow
from app.core.events import DomainEventBus, SubskillToggledEvent
from app.core.security import AuthUser, get_current_user
from app.domain.enums import PriorityLevel, SkillStatus
from app.domain.models import ActivityLog, Subskill, UserSkill
from app.domain.rules import recalculate_skill_progress, slugify

router = APIRouter(prefix="/api/v1/skills", tags=["Skills"])


class CategoryCreateIn(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    description: str = ""


class CategoryUpdateIn(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None


class SkillCreateIn(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    category: str = "General"
    categoryId: Optional[str] = None
    priority: PriorityLevel = PriorityLevel.MEDIUM
    progress: int = 0
    status: Optional[SkillStatus] = None
    notes: str = ""
    subskills: List[Any] = Field(default_factory=list)


class SkillUpdateIn(BaseModel):
    name: Optional[str] = None
    category: Optional[str] = None
    categoryId: Optional[str] = None
    priority: Optional[PriorityLevel] = None
    progress: Optional[int] = None
    status: Optional[SkillStatus] = None
    notes: Optional[str] = None
    subskills: Optional[List[Any]] = None


class SubskillToggleIn(BaseModel):
    is_done: bool


def _serialize_category(cat) -> dict:
    return {
        "id": cat.id,
        "slug": cat.slug,
        "name": cat.name,
        "title": cat.name,
        "description": cat.description or "",
    }


def _serialize_user_skill(us: UserSkill) -> dict:
    cat = us.skill.category if us.skill else None
    return {
        "id": us.id,
        "skill_id": us.skill_id,
        "name": us.skill.name if us.skill else "",
        "title": us.skill.name if us.skill else "",
        "categoryId": (us.skill.category_id if us.skill else None) or "",
        "category": cat.name if cat else "General",
        "priority": us.priority.value,
        "status": us.status.value,
        "progress": us.progress,
        "notes": us.notes,
        "updatedAt": us.updated_at.isoformat() if us.updated_at else None,
        "subskills": [
            {"id": s.id, "title": s.title, "is_done": s.is_done, "done": s.is_done, "order_idx": s.order_idx}
            for s in (us.subskills or [])
        ],
    }


@router.get("/categories")
async def list_categories(
    user: AuthUser = Depends(get_current_user),
    uow: UnitOfWork = Depends(get_uow),
):
    return [_serialize_category(c) for c in uow.skills.list_categories()]


@router.post("/categories", status_code=201)
async def create_category(
    body: CategoryCreateIn,
    user: AuthUser = Depends(get_current_user),
    uow: UnitOfWork = Depends(get_uow),
):
    uow.users.ensure_user(user.uid, email=user.email)
    cat = uow.skills.get_or_create_category(body.name, body.description)
    await uow.commit()
    return _serialize_category(cat)


@router.patch("/categories/{category_id}")
async def update_category(
    category_id: str,
    body: CategoryUpdateIn,
    user: AuthUser = Depends(get_current_user),
    uow: UnitOfWork = Depends(get_uow),
):
    cat = uow.skills.get_category(category_id)
    if not cat:
        raise HTTPException(status_code=404, detail="Category not found")
    if body.name is not None and body.name.strip():
        cat.name = body.name.strip()
        cat.slug = slugify(cat.name)
    if body.description is not None:
        cat.description = body.description
    await uow.commit()
    return _serialize_category(cat)


@router.delete("/categories/{category_id}")
async def delete_category(
    category_id: str,
    user: AuthUser = Depends(get_current_user),
    uow: UnitOfWork = Depends(get_uow),
):
    cat = uow.skills.get_category(category_id)
    if not cat:
        raise HTTPException(status_code=404, detail="Category not found")
    for us in uow.skills.list_with_details(user.uid):
        if us.skill and us.skill.category_id == category_id:
            uow.skills.delete(us)
    uow.session.delete(cat)
    await uow.commit()
    return {"deleted": True}


@router.get("")
async def list_skills(
    user: AuthUser = Depends(get_current_user),
    uow: UnitOfWork = Depends(get_uow),
):
    return [_serialize_user_skill(us) for us in uow.skills.list_with_details(user.uid)]


def _normalize_subskill_entries(items: List[Any]) -> List[tuple[str, bool]]:
    parsed = []
    for item in items:
        if isinstance(item, str) and item.strip():
            parsed.append((item.strip(), False))
        elif isinstance(item, dict):
            title = str(item.get("title") or "").strip()
            if title:
                parsed.append((title, bool(item.get("done") or item.get("is_done"))))
    return parsed


@router.post("", status_code=201)
async def create_skill(
    body: SkillCreateIn,
    user: AuthUser = Depends(get_current_user),
    uow: UnitOfWork = Depends(get_uow),
):
    uow.users.ensure_user(user.uid, email=user.email)
    skill = uow.skills.get_or_create_skill(
        slugify(body.name), body.name.strip(), body.category, category_id=body.categoryId
    )
    existing = uow.skills.get_user_skill_by_skill_id(user.uid, skill.id)
    if existing:
        raise HTTPException(status_code=409, detail="Skill already tracked by user")

    pct = max(0, min(100, int(body.progress or 0)))
    status = body.status or (
        SkillStatus.COMPLETED if pct >= 100 else SkillStatus.IN_PROGRESS if pct > 0 else SkillStatus.NOT_STARTED
    )
    us = UserSkill(user_id=user.uid, skill_id=skill.id, priority=body.priority, progress=pct, status=status, notes=body.notes)
    for idx, (title, is_done) in enumerate(_normalize_subskill_entries(body.subskills)):
        us.subskills.append(Subskill(title=title, is_done=is_done, order_idx=idx))
    if us.subskills and pct == 0:
        recalculate_skill_progress(us)
    uow.skills.add(us)
    await uow.commit()
    uow.session.refresh(us)
    return _serialize_user_skill(us)


@router.patch("/{user_skill_id}")
async def update_skill(
    user_skill_id: str,
    body: SkillUpdateIn,
    user: AuthUser = Depends(get_current_user),
    uow: UnitOfWork = Depends(get_uow),
):
    us = await uow.skills.get(user_skill_id)
    if not us or us.user_id != user.uid:
        raise HTTPException(status_code=404, detail="Skill not found")

    if body.name is not None and body.name.strip() and us.skill:
        us.skill.name = body.name.strip()
        us.skill.slug = slugify(body.name.strip())
    if (body.categoryId or body.category) and us.skill:
        cat = uow.skills.get_category(body.categoryId) if body.categoryId else None
        if not cat and body.category:
            cat = uow.skills.get_or_create_category(body.category)
        if cat:
            us.skill.category_id = cat.id
    if body.priority is not None:
        us.priority = body.priority
    if body.notes is not None:
        us.notes = body.notes
    if body.subskills is not None:
        us.subskills.clear()
        uow.session.flush()
        for idx, (title, is_done) in enumerate(_normalize_subskill_entries(body.subskills)):
            us.subskills.append(Subskill(title=title, is_done=is_done, order_idx=idx))
        if body.progress is None and us.subskills:
            recalculate_skill_progress(us)
    if body.progress is not None:
        pct = max(0, min(100, int(body.progress)))
        us.progress = pct
        us.status = body.status or (
            SkillStatus.COMPLETED if pct >= 100 else SkillStatus.IN_PROGRESS if pct > 0 else SkillStatus.NOT_STARTED
        )
    elif body.status is not None:
        us.status = body.status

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
