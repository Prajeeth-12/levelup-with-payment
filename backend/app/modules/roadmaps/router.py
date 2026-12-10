from typing import Any, Dict, List
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.core.database import UnitOfWork, get_uow
from app.core.events import DomainEventBus
from app.core.quotas import QuotaGuard
from app.core.security import AuthUser, get_current_user
from app.domain.models import Roadmap
from app.modules.roadmaps.use_cases import AdoptRoadmapUseCase

router = APIRouter(prefix="/api/v1/roadmaps", tags=["Roadmaps"])


class RoadmapAdoptIn(BaseModel):
    title: str = Field(..., min_length=1, max_length=160)
    target_role: str = ""
    match_score: float = 0.0
    missing_skills: List[Any] = Field(default_factory=list)
    phases: List[Dict[str, Any]] = Field(default_factory=list)
    career_decision: Dict[str, Any] = Field(default_factory=dict)


def _serialize_roadmap(rm: Roadmap) -> dict:
    return {
        "id": rm.id,
        "title": rm.title,
        "is_active": rm.is_active,
        "career_decision": rm.career_decision,
        "phases": [
            {
                "id": p.id,
                "order": p.phase_order,
                "title": p.title,
                "estimated_hours": p.estimated_hours,
                "status": p.status.value,
            }
            for p in (rm.phases or [])
        ],
    }


@router.get("")
async def list_roadmaps(user: AuthUser = Depends(get_current_user), uow: UnitOfWork = Depends(get_uow)):
    return [_serialize_roadmap(r) for r in uow.roadmaps.list_with_phases(user.uid)]


@router.post("/adopt", status_code=201)
async def adopt_roadmap(
    body: RoadmapAdoptIn,
    user: AuthUser = Depends(get_current_user),
    uow: UnitOfWork = Depends(get_uow),
):
    await QuotaGuard.check_active_roadmap_limit(uow, user.uid)
    use_case = AdoptRoadmapUseCase(uow, DomainEventBus())
    rm = await use_case.execute(user.uid, body.model_dump())
    return _serialize_roadmap(rm)


@router.post("/{roadmap_id}/activate")
async def activate_roadmap(
    roadmap_id: str,
    user: AuthUser = Depends(get_current_user),
    uow: UnitOfWork = Depends(get_uow),
):
    rm = await uow.roadmaps.get(roadmap_id)
    if not rm or rm.user_id != user.uid:
        raise HTTPException(status_code=404, detail="Roadmap not found")
    uow.roadmaps.deactivate_all(user.uid)
    rm.is_active = True
    await uow.commit()
    return _serialize_roadmap(rm)


@router.delete("/{roadmap_id}")
async def delete_roadmap(
    roadmap_id: str,
    user: AuthUser = Depends(get_current_user),
    uow: UnitOfWork = Depends(get_uow),
):
    rm = await uow.roadmaps.get(roadmap_id)
    if not rm or rm.user_id != user.uid:
        raise HTTPException(status_code=404, detail="Roadmap not found")
    uow.roadmaps.delete(rm)
    await uow.commit()
    return {"deleted": True}
