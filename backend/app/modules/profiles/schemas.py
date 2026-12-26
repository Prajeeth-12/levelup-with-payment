from typing import List, Optional
from pydantic import BaseModel, Field, field_validator, model_validator

from app.domain.enums import LearningPace


def _coerce_str_list(v) -> List[str]:
    if v is None:
        return []
    if isinstance(v, str):
        return [s.strip() for s in v.split(",") if s.strip()]
    if isinstance(v, list):
        return [str(s).strip() for s in v if str(s).strip()]
    return []


class LearnerProfileIn(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    target_role: Optional[str] = Field(default=None, max_length=120)
    goals: Optional[str] = Field(default=None, max_length=240)
    education: Optional[str] = Field(default=None, max_length=120)
    hours_per_week: int = Field(default=10, ge=1, le=60)
    learning_pace: LearningPace = LearningPace.MEDIUM
    skills: List[str] = Field(default_factory=list)
    interests: List[str] = Field(default_factory=list)
    experience: Optional[str] = None

    @field_validator("skills", "interests", mode="before")
    @classmethod
    def normalize_tags(cls, value) -> List[str]:
        return _coerce_str_list(value)

    @model_validator(mode="after")
    def sync_target_role(self):
        role = (self.target_role or self.goals or "").strip()
        if not role:
            raise ValueError("target_role or goals cannot be blank")
        self.name = self.name.strip()
        if not self.name:
            raise ValueError("name cannot be blank")
        self.target_role = role[:120]
        return self
