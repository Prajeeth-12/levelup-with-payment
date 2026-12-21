from datetime import datetime, timezone
from fastapi import Depends, HTTPException

from app.core.config import settings
from app.core.database import UnitOfWork, get_uow
from app.core.security import AuthUser, get_current_user
from app.domain.models import UsageQuota


def _current_period_ym() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m")


class QuotaGuard:
    """Enforces Free vs. Pro tier entitlements and monthly quotas cleanly."""

    @staticmethod
    async def require_pro(
        user: AuthUser = Depends(get_current_user),
        uow: UnitOfWork = Depends(get_uow),
    ) -> AuthUser:
        if not settings.BILLING_ENABLED:
            return user
        plan = uow.billing.get_effective_plan(user.uid)
        if not plan or not plan.ai_features_enabled:
            raise HTTPException(
                status_code=402,
                detail="Pro subscription required for this AI feature. Upgrade to unlock.",
            )
        return user

    @staticmethod
    async def check_active_roadmap_limit(uow: UnitOfWork, user_id: str) -> None:
        if not settings.BILLING_ENABLED:
            return
        plan = uow.billing.get_effective_plan(user_id)
        if not plan or plan.max_active_roadmaps is None:
            return
        existing = uow.roadmaps.list_by_user(user_id)
        if len(existing) >= plan.max_active_roadmaps:
            raise HTTPException(
                status_code=402,
                detail=f"Free tier supports at most {plan.max_active_roadmaps} roadmap. Upgrade to Pro for unlimited roadmaps.",
            )

    @staticmethod
    async def consume_monthly_quota(uow: UnitOfWork, user_id: str, feature_key: str) -> int:
        plan = uow.billing.get_effective_plan(user_id)
        period = _current_period_ym()
        quota = uow.billing.get_usage_quota(user_id, feature_key, period)
        if not quota:
            quota = UsageQuota(user_id=user_id, feature_key=feature_key, period_ym=period, used_count=0)
            uow.session.add(quota)
            uow.session.flush()

        limit = plan.monthly_gap_limit if (settings.BILLING_ENABLED and plan and feature_key == "gap_analysis") else None
        if limit is not None and quota.used_count >= limit:
            raise HTTPException(
                status_code=402,
                detail=f"Monthly free quota ({limit}/month) reached for {feature_key}. Upgrade to Pro for unlimited access.",
            )

        quota.used_count += 1
        uow.session.flush()
        return quota.used_count
