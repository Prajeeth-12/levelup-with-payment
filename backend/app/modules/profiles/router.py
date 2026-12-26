from fastapi import APIRouter, Depends

from app.core.database import UnitOfWork, get_uow
from app.core.security import AuthUser, get_current_user
from app.domain.models import LearnerProfile
from app.modules.profiles.schemas import LearnerProfileIn

router = APIRouter(prefix="/api/v1/profiles", tags=["Profiles"])


def _serialize_profile(profile: LearnerProfile) -> dict:
    return {
        "user_id": profile.user_id,
        "name": profile.name,
        "target_role": profile.target_role,
        "goals": profile.target_role,
        "education": profile.education or "",
        "skills": profile.skills_json or [],
        "interests": profile.interests_json or [],
        "hours_per_week": profile.hours_per_week,
        "learning_pace": profile.learning_pace.value,
        "experience": profile.experience or "",
    }


@router.get("/me")
async def get_my_profile(
    user: AuthUser = Depends(get_current_user),
    uow: UnitOfWork = Depends(get_uow),
):
    profile = uow.users.get_profile(user.uid)
    if not profile:
        return {"user_id": user.uid, "profile": None}
    return _serialize_profile(profile)


@router.post("/me")
async def upsert_my_profile(
    body: LearnerProfileIn,
    user: AuthUser = Depends(get_current_user),
    uow: UnitOfWork = Depends(get_uow),
):
    uow.users.ensure_user(user.uid, email=user.email)
    profile = uow.users.get_profile(user.uid)
    if not profile:
        profile = LearnerProfile(
            user_id=user.uid,
            name=body.name,
            target_role=body.target_role or "Software Engineer",
            education=body.education,
            skills_json=list(body.skills or []),
            interests_json=list(body.interests or []),
            hours_per_week=body.hours_per_week,
            learning_pace=body.learning_pace,
            experience=body.experience,
        )
        uow.session.add(profile)
    else:
        profile.name = body.name
        profile.target_role = body.target_role or profile.target_role
        profile.education = body.education
        profile.skills_json = list(body.skills or [])
        profile.interests_json = list(body.interests or [])
        profile.hours_per_week = body.hours_per_week
        profile.learning_pace = body.learning_pace
        profile.experience = body.experience

    await uow.commit()
    return _serialize_profile(profile)
