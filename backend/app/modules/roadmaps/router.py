from datetime import datetime, timezone
from typing import Any, Dict, List, Literal, Optional
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.core.database import UnitOfWork, get_uow
from app.core.events import DomainEventBus
from app.core.security import AuthUser, get_current_user
from app.domain.enums import RoadmapPhaseStatus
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
    learning_roadmap: Optional[Dict[str, Any]] = None


class PhaseProgressIn(BaseModel):
    status: Literal["pending", "completed"]


def _serialize_roadmap(rm: Roadmap) -> dict:
    raw_cd = dict(rm.career_decision or {})
    stored_lr = dict(raw_cd.pop("learning_roadmap", {}) or {})
    stored_phases = list(stored_lr.get("roadmap") or [])
    db_phases = sorted(rm.phases or [], key=lambda p: p.phase_order)

    merged_phases = []
    completed_count = 0
    for idx, p in enumerate(db_phases):
        status_str = "completed" if p.status == RoadmapPhaseStatus.COMPLETED else "pending"
        if status_str == "completed":
            completed_count += 1
        base_phase = dict(stored_phases[idx]) if idx < len(stored_phases) else {"phase": p.title}
        base_phase.setdefault("phase", p.title)
        base_phase["estimated_hours"] = p.estimated_hours
        base_phase["status"] = status_str
        merged_phases.append(base_phase)

    total_hours = stored_lr.get("total_estimated_hours") or sum(p.estimated_hours for p in db_phases)
    learning_roadmap = {
        "duration_months": stored_lr.get("duration_months") or max(1, round(total_hours / 40)),
        "total_estimated_hours": total_hours,
        "weeks_to_readiness": stored_lr.get("weeks_to_readiness") or max(1, round(total_hours / 10)),
        "roadmap": merged_phases,
    }
    total_count = len(db_phases)
    return {
        "id": rm.id,
        "title": rm.title,
        "is_active": rm.is_active,
        "career_decision": raw_cd,
        "learning_roadmap": learning_roadmap,
        "progress": {
            "completed_phases": completed_count,
            "total_phases": total_count,
            "completion_percentage": round((completed_count / total_count) * 100) if total_count else 0,
        },
        "phases": [
            {
                "id": p.id,
                "order": p.phase_order,
                "title": p.title,
                "estimated_hours": p.estimated_hours,
                "status": p.status.value,
            }
            for p in db_phases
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


@router.patch("/{roadmap_id}/phases/{phase_index}")
async def update_phase_progress(
    roadmap_id: str,
    phase_index: int,
    body: PhaseProgressIn,
    user: AuthUser = Depends(get_current_user),
    uow: UnitOfWork = Depends(get_uow),
):
    rm = await uow.roadmaps.get(roadmap_id)
    if not rm or rm.user_id != user.uid:
        raise HTTPException(status_code=404, detail="Roadmap not found")
    phases = sorted(rm.phases or [], key=lambda p: p.phase_order)
    target = next((p for p in phases if p.phase_order == phase_index), None)
    if not target and 0 <= phase_index < len(phases):
        target = phases[phase_index]
    if not target:
        raise HTTPException(status_code=404, detail="Roadmap phase not found")

    if body.status == "completed":
        target.status = RoadmapPhaseStatus.COMPLETED
        target.completed_at = datetime.now(timezone.utc)
    else:
        target.status = RoadmapPhaseStatus.PENDING
        target.completed_at = None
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
