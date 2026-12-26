from datetime import datetime, timezone
from typing import Any, Dict, List

from app.core.database import UnitOfWork
from app.core.events import DomainEventBus
from app.domain.enums import PriorityLevel, RoadmapPhaseStatus
from app.domain.models import (
    ActivityLog,
    GapAnalysis,
    LearnerProfile,
    Roadmap,
    RoadmapPhase,
    Subskill,
    Task,
    UserSkill,
)
from app.domain.rules import slugify


async def save_adopted_roadmap_and_profile(
    uow: UnitOfWork,
    user_id: str,
    *,
    title: str,
    career_decision: Dict[str, Any],
    learning_roadmap: Dict[str, Any],
    skills: List[str],
    experience: str = "",
    hours_per_week: int = 10,
) -> Roadmap:
    """Persist an adopted rich roadmap + phases and update LearnerProfile inside SQL."""
    uow.users.ensure_user(user_id)
    uow.roadmaps.deactivate_all(user_id)

    stored_cd = dict(career_decision or {})
    stored_cd["learning_roadmap"] = learning_roadmap

    roadmap = Roadmap(
        user_id=user_id,
        title=(title or "Learning Roadmap")[:160],
        career_decision=stored_cd,
        is_active=True,
    )
    for idx, p in enumerate(learning_roadmap.get("roadmap") or []):
        status = RoadmapPhaseStatus.COMPLETED if p.get("status") == "completed" else RoadmapPhaseStatus.PENDING
        roadmap.phases.append(
            RoadmapPhase(
                phase_order=idx,
                title=(p.get("phase") or f"Phase {idx + 1}")[:200],
                estimated_hours=int(p.get("estimated_hours") or 10),
                status=status,
                completed_at=datetime.now(timezone.utc) if status == RoadmapPhaseStatus.COMPLETED else None,
            )
        )
    uow.roadmaps.add(roadmap)
    uow.session.flush()

    profile = uow.users.get_profile(user_id)
    clean_skills = [str(s).strip() for s in (skills or []) if str(s).strip()][:15]
    if not profile:
        uow.session.add(
            LearnerProfile(
                user_id=user_id,
                name="LevelUP Learner",
                target_role=(title or "Software Engineer")[:120],
                skills_json=clean_skills,
                interests_json=[title] if title else [],
                hours_per_week=max(1, min(60, int(hours_per_week or 10))),
                experience=experience or None,
            )
        )
    else:
        if title:
            profile.target_role = title[:120]
        if clean_skills:
            profile.skills_json = clean_skills
        if experience:
            profile.experience = experience

    await uow.commit()
    return roadmap


class RoadmapFactory:
    """Factory converting gap-analysis or AI payloads into normalized ORM entities."""

    @staticmethod
    def build_from_payload(user_id: str, payload: Dict[str, Any], gap_id: str | None) -> Roadmap:
        career_decision = dict(payload.get("career_decision") or {"target_role": payload.get("target_role", "")})
        if payload.get("learning_roadmap"):
            career_decision["learning_roadmap"] = payload["learning_roadmap"]
        roadmap = Roadmap(
            user_id=user_id,
            gap_analysis_id=gap_id,
            title=(payload.get("title") or payload.get("target_role") or "Learning Roadmap")[:160],
            career_decision=career_decision,
            is_active=True,
        )
        phases_input = payload.get("phases") or (payload.get("learning_roadmap") or {}).get("roadmap") or []
        for idx, phase_data in enumerate(phases_input):
            roadmap.phases.append(
                RoadmapPhase(
                    phase_order=idx,
                    title=(phase_data.get("title") or phase_data.get("phase") or f"Phase {idx + 1}")[:200],
                    estimated_hours=int(phase_data.get("estimated_hours", 10)),
                    status=RoadmapPhaseStatus.PENDING,
                )
            )
        return roadmap


class AdoptRoadmapUseCase:
    """Atomically adopts a gap analysis into an active roadmap, skills, and starter tasks."""

    def __init__(self, uow: UnitOfWork, bus: DomainEventBus):
        self.uow = uow
        self.bus = bus

    async def execute(self, user_id: str, payload: Dict[str, Any]) -> Roadmap:
        self.uow.users.ensure_user(user_id)

        gap = GapAnalysis(
            user_id=user_id,
            target_role=payload.get("target_role") or payload.get("title") or "Target Role",
            match_score=float(payload.get("match_score", 0.0)),
            missing_skills=list(payload.get("missing_skills") or []),
        )
        self.uow.roadmaps.add_gap_analysis(gap)
        self.uow.session.flush()

        # Deactivate existing active roadmap before inserting the new active one
        self.uow.roadmaps.deactivate_all(user_id)

        roadmap = RoadmapFactory.build_from_payload(user_id, payload, gap.id)
        self.uow.roadmaps.add(roadmap)
        self.uow.session.flush()

        # Upsert missing skills as UserSkills
        for raw_skill in payload.get("missing_skills") or []:
            skill_name = raw_skill if isinstance(raw_skill, str) else raw_skill.get("name", "")
            if not skill_name.strip():
                continue
            skill = self.uow.skills.get_or_create_skill(slugify(skill_name), skill_name.strip())
            existing_us = self.uow.skills.get_user_skill_by_skill_id(user_id, skill.id)
            if not existing_us:
                us = UserSkill(user_id=user_id, skill_id=skill.id, priority=PriorityLevel.HIGH)
                us.subskills.append(Subskill(title=f"Learn {skill.name} fundamentals", order_idx=0))
                self.uow.skills.add(us)

        # Seed starter tasks linked to each RoadmapPhase
        for idx, phase_data in enumerate(payload.get("phases") or []):
            phase_obj = roadmap.phases[idx]
            for task_title in phase_data.get("tasks") or []:
                self.uow.tasks.add(
                    Task(
                        user_id=user_id,
                        phase_id=phase_obj.id,
                        title=str(task_title),
                        priority=PriorityLevel.MEDIUM,
                    )
                )

        self.uow.activities.add(
            ActivityLog(user_id=user_id, event_type="ROADMAP_ADOPTED", payload={"roadmap_id": roadmap.id})
        )
        await self.uow.commit()
        return roadmap
