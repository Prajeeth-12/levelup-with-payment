from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.domain.models import (
    ActivityLog,
    GapAnalysis,
    Goal,
    LearnerProfile,
    PortfolioProject,
    Roadmap,
    Skill,
    SkillCategory,
    Task,
    User,
    UserSkill,
)
from app.repositories.base import BaseRepository


class UserRepository(BaseRepository[User]):
    def __init__(self, session: Session):
        super().__init__(session, User)

    def get_by_username(self, username: str) -> Optional[User]:
        stmt = select(User).where(User.username == username)
        return self.session.execute(stmt).scalar_one_or_none()

    def get_profile(self, user_id: str) -> Optional[LearnerProfile]:
        return self.session.get(LearnerProfile, user_id)

    def ensure_user(self, user_id: str, email: Optional[str] = None) -> User:
        user = self.session.get(User, user_id)
        if not user:
            user = User(id=user_id, email=email, username=user_id[:32])
            self.session.add(user)
            self.session.flush()
        return user


class SkillRepository(BaseRepository[UserSkill]):
    def __init__(self, session: Session):
        super().__init__(session, UserSkill)

    def list_with_details(self, user_id: str) -> list[UserSkill]:
        stmt = (
            select(UserSkill)
            .options(selectinload(UserSkill.skill), selectinload(UserSkill.subskills))
            .where(UserSkill.user_id == user_id)
        )
        return list(self.session.execute(stmt).scalars().all())

    def get_or_create_skill(self, slug: str, name: str, category_name: str = "General") -> Skill:
        stmt = select(Skill).where(Skill.slug == slug)
        skill = self.session.execute(stmt).scalar_one_or_none()
        if skill:
            return skill

        cat_slug = category_name.lower().replace(" ", "-") or "general"
        cat = self.session.execute(select(SkillCategory).where(SkillCategory.slug == cat_slug)).scalar_one_or_none()
        if not cat:
            cat = SkillCategory(slug=cat_slug, name=category_name)
            self.session.add(cat)
            self.session.flush()

        skill = Skill(slug=slug, name=name, category_id=cat.id, is_canonical=False)
        self.session.add(skill)
        self.session.flush()
        return skill

    def get_user_skill_by_skill_id(self, user_id: str, skill_id: str) -> Optional[UserSkill]:
        stmt = select(UserSkill).where(UserSkill.user_id == user_id, UserSkill.skill_id == skill_id)
        return self.session.execute(stmt).scalar_one_or_none()


class RoadmapRepository(BaseRepository[Roadmap]):
    def __init__(self, session: Session):
        super().__init__(session, Roadmap)

    def list_with_phases(self, user_id: str) -> list[Roadmap]:
        stmt = (
            select(Roadmap)
            .options(selectinload(Roadmap.phases))
            .where(Roadmap.user_id == user_id)
            .order_by(Roadmap.updated_at.desc())
        )
        return list(self.session.execute(stmt).scalars().all())

    def get_active(self, user_id: str) -> Optional[Roadmap]:
        stmt = (
            select(Roadmap)
            .options(selectinload(Roadmap.phases))
            .where(Roadmap.user_id == user_id, Roadmap.is_active.is_(True))
        )
        return self.session.execute(stmt).scalar_one_or_none()

    def deactivate_all(self, user_id: str) -> None:
        for rm in self.list_by_user(user_id):
            if rm.is_active:
                rm.is_active = False
        self.session.flush()

    def add_gap_analysis(self, analysis: GapAnalysis) -> GapAnalysis:
        self.session.add(analysis)
        return analysis


class TaskRepository(BaseRepository[Task]):
    def __init__(self, session: Session):
        super().__init__(session, Task)


class GoalRepository(BaseRepository[Goal]):
    def __init__(self, session: Session):
        super().__init__(session, Goal)


class PortfolioRepository(BaseRepository[PortfolioProject]):
    def __init__(self, session: Session):
        super().__init__(session, PortfolioProject)

    def list_public_by_user(self, user_id: str) -> list[PortfolioProject]:
        stmt = select(PortfolioProject).where(
            PortfolioProject.user_id == user_id, PortfolioProject.is_public.is_(True)
        )
        return list(self.session.execute(stmt).scalars().all())


class ActivityRepository:
    def __init__(self, session: Session):
        self.session = session

    def add(self, log: ActivityLog) -> ActivityLog:
        self.session.add(log)
        return log

    def list_recent(self, user_id: str, limit: int = 30) -> list[ActivityLog]:
        stmt = (
            select(ActivityLog)
            .where(ActivityLog.user_id == user_id)
            .order_by(ActivityLog.created_at.desc())
            .limit(limit)
        )
        return list(self.session.execute(stmt).scalars().all())
