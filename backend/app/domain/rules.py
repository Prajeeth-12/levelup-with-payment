import re
from app.domain.enums import SkillStatus
from app.domain.models import UserSkill


def slugify(value: str) -> str:
    cleaned = re.sub(r"[^a-z0-9]+", "-", str(value or "").lower().strip()).strip("-")
    return cleaned or "item"


def recalculate_skill_progress(user_skill: UserSkill) -> int:
    """Pure domain rule computing progress % and SkillStatus from subskills."""
    subskills = user_skill.subskills or []
    if not subskills:
        return user_skill.progress

    done_count = sum(1 for item in subskills if item.is_done)
    pct = round((done_count / len(subskills)) * 100)
    user_skill.progress = pct
    if pct == 100:
        user_skill.status = SkillStatus.COMPLETED
    elif pct > 0:
        user_skill.status = SkillStatus.IN_PROGRESS
    else:
        user_skill.status = SkillStatus.NOT_STARTED
    return pct
