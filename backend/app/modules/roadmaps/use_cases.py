from typing import Any, Dict

from app.core.database import UnitOfWork
from app.core.events import DomainEventBus
from app.domain.enums import PriorityLevel, RoadmapPhaseStatus
from app.domain.models import (
    ActivityLog,
    GapAnalysis,
    Roadmap,
    RoadmapPhase,
    Subskill,
    Task,
    UserSkill,
)
from app.domain.rules import slugify


class RoadmapFactory:
    """Factory converting gap-analysis or AI payloads into normalized ORM entities."""

    @staticmethod
    def build_from_payload(user_id: str, payload: Dict[str, Any], gap_id: str | None) -> Roadmap:
        roadmap = Roadmap(
            user_id=user_id,
            gap_analysis_id=gap_id,
            title=payload.get("title") or payload.get("target_role") or "Learning Roadmap",
            career_decision=payload.get("career_decision") or {"target_role": payload.get("target_role", "")},
            is_active=True,
        )
        for idx, phase_data in enumerate(payload.get("phases") or []):
            roadmap.phases.append(
                RoadmapPhase(
                    phase_order=idx,
                    title=phase_data.get("title") or f"Phase {idx + 1}",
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
