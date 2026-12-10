from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.domain.enums import PlanCode, SubscriptionStatus
from app.domain.models import PaymentTransaction, Plan, Subscription, UsageQuota


class BillingRepository:
    """Data access for subscription plans, entitlements, transactions, and quotas."""

    def __init__(self, session: Session):
        self.session = session

    async def get_plan_by_code(self, code: PlanCode) -> Optional[Plan]:
        stmt = select(Plan).where(Plan.code == code)
        return self.session.execute(stmt).scalar_one_or_none()

    def list_plans(self) -> list[Plan]:
        return list(self.session.execute(select(Plan).order_by(Plan.price_cents)).scalars().all())

    def get_subscription(self, user_id: str) -> Optional[Subscription]:
        stmt = (
            select(Subscription)
            .options(selectinload(Subscription.plan))
            .where(Subscription.user_id == user_id)
        )
        return self.session.execute(stmt).scalar_one_or_none()

    def get_effective_plan(self, user_id: str) -> Optional[Plan]:
        sub = self.get_subscription(user_id)
        if sub and sub.status == SubscriptionStatus.ACTIVE:
            return sub.plan
        return self.session.execute(select(Plan).where(Plan.code == PlanCode.FREE)).scalar_one_or_none()

    def add_transaction(self, tx: PaymentTransaction) -> PaymentTransaction:
        self.session.add(tx)
        return tx

    def get_transaction_by_idempotency(self, key: str) -> Optional[PaymentTransaction]:
        stmt = select(PaymentTransaction).where(PaymentTransaction.idempotency_key == key)
        return self.session.execute(stmt).scalar_one_or_none()

    def get_usage_quota(self, user_id: str, feature_key: str, period_ym: str) -> Optional[UsageQuota]:
        stmt = select(UsageQuota).where(
            UsageQuota.user_id == user_id,
            UsageQuota.feature_key == feature_key,
            UsageQuota.period_ym == period_ym,
        )
        return self.session.execute(stmt).scalar_one_or_none()
