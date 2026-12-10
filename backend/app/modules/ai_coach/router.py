from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app.adapters.llm.provider import LLMProvider, get_llm_provider
from app.core.database import UnitOfWork, get_uow
from app.core.quotas import QuotaGuard
from app.core.security import AuthUser, get_current_user

router = APIRouter(prefix="/api/v1/ai-coach", tags=["AI Coach (Pro)"])


class DiagnosticQuizIn(BaseModel):
    topic: str


@router.post("/diagnostic-quiz")
async def generate_diagnostic_quiz(
    body: DiagnosticQuizIn,
    user: AuthUser = Depends(QuotaGuard.require_pro),
    llm: LLMProvider = Depends(get_llm_provider),
):
    fallback = {
        "topic": body.topic,
        "questions": [
            {
                "q": f"What is the primary goal when structuring {body.topic} cleanly?",
                "options": ["Separation of concerns", "Global mutable state", "Hardcoded SQL"],
                "answer_index": 0,
            }
        ],
    }
    return await llm.generate_json(
        "Generate 3 concise multiple-choice diagnostic questions as JSON.",
        {"topic": body.topic},
        fallback=fallback,
    )


@router.post("/gap-quota-check")
async def consume_gap_quota(
    user: AuthUser = Depends(get_current_user),
    uow: UnitOfWork = Depends(get_uow),
):
    used = await QuotaGuard.consume_monthly_quota(uow, user.uid, "gap_analysis")
    await uow.commit()
    return {"allowed": True, "used_count": used}
