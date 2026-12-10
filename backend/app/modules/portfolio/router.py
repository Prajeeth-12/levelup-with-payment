from typing import Optional
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.core.database import UnitOfWork, get_uow
from app.core.security import AuthUser, get_current_user
from app.domain.enums import SkillStatus
from app.domain.models import PortfolioProject

router = APIRouter(prefix="/api/v1", tags=["Portfolio"])


class ProjectCreateIn(BaseModel):
    title: str = Field(..., min_length=1, max_length=160)
    summary: str = ""
    repo_url: Optional[str] = None
    user_skill_id: Optional[str] = None
    is_public: bool = False


class ProjectUpdateIn(BaseModel):
    is_public: Optional[bool] = None
    title: Optional[str] = None
    summary: Optional[str] = None


def _serialize_project(p: PortfolioProject) -> dict:
    return {
        "id": p.id,
        "title": p.title,
        "summary": p.summary,
        "repo_url": p.repo_url,
        "is_public": p.is_public,
        "ai_review_score": p.ai_review_score,
    }


@router.get("/portfolio/projects")
async def list_my_projects(
    user: AuthUser = Depends(get_current_user),
    uow: UnitOfWork = Depends(get_uow),
):
    return [_serialize_project(p) for p in uow.portfolio.list_by_user(user.uid)]


@router.post("/portfolio/projects", status_code=201)
async def create_project(
    body: ProjectCreateIn,
    user: AuthUser = Depends(get_current_user),
    uow: UnitOfWork = Depends(get_uow),
):
    uow.users.ensure_user(user.uid, email=user.email)
    project = PortfolioProject(
        user_id=user.uid,
        title=body.title.strip(),
        summary=body.summary.strip(),
        repo_url=body.repo_url,
        user_skill_id=body.user_skill_id,
        is_public=body.is_public,
    )
    uow.portfolio.add(project)
    await uow.commit()
    return _serialize_project(project)


@router.patch("/portfolio/projects/{project_id}")
async def update_project(
    project_id: str,
    body: ProjectUpdateIn,
    user: AuthUser = Depends(get_current_user),
    uow: UnitOfWork = Depends(get_uow),
):
    project = await uow.portfolio.get(project_id)
    if not project or project.user_id != user.uid:
        raise HTTPException(status_code=404, detail="Project not found")
    if body.is_public is not None:
        project.is_public = body.is_public
    if body.title is not None:
        project.title = body.title.strip()
    if body.summary is not None:
        project.summary = body.summary.strip()
    await uow.commit()
    return _serialize_project(project)


@router.get("/u/{username}")
async def get_public_portfolio(username: str, uow: UnitOfWork = Depends(get_uow)):
    user = uow.users.get_by_username(username)
    if not user:
        raise HTTPException(status_code=404, detail="Public portfolio not found")

    profile = uow.users.get_profile(user.id)
    skills = uow.skills.list_with_details(user.id)
    public_projects = uow.portfolio.list_public_by_user(user.id)
    return {
        "username": user.username,
        "name": profile.name if profile else user.username,
        "target_role": profile.target_role if profile else "",
        "completed_skills": sum(1 for s in skills if s.status == SkillStatus.COMPLETED),
        "total_skills": len(skills),
        "projects": [_serialize_project(p) for p in public_projects],
    }
