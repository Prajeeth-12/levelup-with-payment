from typing import List, Optional
from pydantic import BaseModel, Field, field_validator

from app.domain.enums import LearningPace


class LearnerProfileIn(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    target_role: str = Field(..., min_length=1, max_length=120)
    hours_per_week: int = Field(default=10, ge=1, le=60)
    learning_pace: LearningPace = LearningPace.MEDIUM
    skills: List[str] = Field(default_factory=list)
    interests: List[str] = Field(default_factory=list)
    experience: Optional[str] = None

    @field_validator("name", "target_role")
    @classmethod
    def must_not_be_blank(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field cannot be blank")
        return cleaned
