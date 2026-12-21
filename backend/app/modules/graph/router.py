from fastapi import APIRouter, Depends, Query

from app.core.database import UnitOfWork, get_uow
from app.core.security import AuthUser, get_current_user
from app.modules.graph.builder import GraphBuilder

router = APIRouter(prefix="/api/v1/graph", tags=["Knowledge Graph"])


@router.get("")
async def get_knowledge_graph(
    mode: str = Query(default="all", pattern="^(all|skills|vault)$"),
    user: AuthUser = Depends(get_current_user),
    uow: UnitOfWork = Depends(get_uow),
):
    skills = uow.skills.list_with_details(user.uid) if mode in ("all", "skills") else []
    roadmaps = uow.roadmaps.list_with_phases(user.uid) if mode in ("all", "skills") else []
    notes = uow.vault.list_by_user(user.uid) if mode in ("all", "vault") else []
    tasks = uow.tasks.list_by_user(user.uid) if mode in ("all", "vault") else []
    return GraphBuilder.build(skills=skills, roadmaps=roadmaps, notes=notes, tasks=tasks, mode=mode)
