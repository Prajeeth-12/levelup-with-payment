import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional
from fastapi import APIRouter, Depends, Header, HTTPException, Request
from pydantic import BaseModel

from app.adapters.payment.gateway import PaymentGateway, get_payment_gateway
from app.core.config import settings
from app.core.database import UnitOfWork, get_uow
from app.core.quotas import _current_period_ym
from app.core.security import AuthUser, get_current_user
from app.domain.enums import PaymentStatus, PlanCode, SubscriptionStatus
from app.domain.models import ActivityLog, PaymentTransaction, Subscription


def _require_billing_enabled() -> None:
    if not settings.BILLING_ENABLED:
        raise HTTPException(status_code=404, detail="Billing is disabled")


router = APIRouter(
    prefix="/api/v1/billing",
    tags=["Billing"],
    dependencies=[Depends(_require_billing_enabled)],
)


class CheckoutIn(BaseModel):
    plan_code: PlanCode


@router.get("/plans")
async def list_plans(uow: UnitOfWork = Depends(get_uow)):
    plans = uow.billing.list_plans()
    return [
        {
            "id": p.id,
            "code": p.code.value,
            "name": p.name,
            "price_cents": p.price_cents,
            "max_active_roadmaps": p.max_active_roadmaps,
            "monthly_gap_limit": p.monthly_gap_limit,
            "ai_features_enabled": p.ai_features_enabled,
        }
        for p in plans
    ]


@router.get("/status")
async def get_billing_status(
    user: AuthUser = Depends(get_current_user),
    uow: UnitOfWork = Depends(get_uow),
):
    uow.users.ensure_user(user.uid, email=user.email)
    plan = uow.billing.get_effective_plan(user.uid)
    quota = uow.billing.get_usage_quota(user.uid, "gap_analysis", _current_period_ym())
    return {
        "user_id": user.uid,
        "plan_code": plan.code.value if plan else PlanCode.FREE.value,
        "plan_name": plan.name if plan else "Free",
        "max_active_roadmaps": plan.max_active_roadmaps if plan else 1,
        "monthly_gap_limit": plan.monthly_gap_limit if plan else 2,
        "gap_analyses_used": quota.used_count if quota else 0,
        "ai_features_enabled": plan.ai_features_enabled if plan else False,
    }


@router.post("/checkout")
async def create_checkout(
    body: CheckoutIn,
    user: AuthUser = Depends(get_current_user),
    uow: UnitOfWork = Depends(get_uow),
    gateway: PaymentGateway = Depends(get_payment_gateway),
    idempotency_key: Optional[str] = Header(default=None, alias="Idempotency-Key"),
):
    if body.plan_code == PlanCode.FREE:
        raise HTTPException(status_code=400, detail="Cannot checkout Free plan")

    uow.users.ensure_user(user.uid, email=user.email)
    plan = await uow.billing.get_plan_by_code(body.plan_code)
    if not plan:
        raise HTTPException(status_code=404, detail="Plan not found")

    key = idempotency_key or str(uuid.uuid4())
    existing_tx = uow.billing.get_transaction_by_idempotency(key)
    result = await gateway.create_checkout(user.uid, plan.code, plan.price_cents, key)

    if not existing_tx:
        uow.billing.add_transaction(
            PaymentTransaction(
                user_id=user.uid,
                plan_code=plan.code,
                amount_cents=plan.price_cents,
                currency="USD",
                status=PaymentStatus.CREATED,
                idempotency_key=key,
                provider_payment_id=result.provider_payment_id,
            )
        )
        await uow.commit()

    return {
        "checkout_url": result.checkout_url,
        "idempotency_key": key,
        "plan_code": plan.code.value,
    }


@router.post("/webhook")
async def billing_webhook(
    request: Request,
    uow: UnitOfWork = Depends(get_uow),
    gateway: PaymentGateway = Depends(get_payment_gateway),
    signature: str = Header(default="", alias="X-Webhook-Signature"),
):
    raw_body = await request.body()
    try:
        event = gateway.verify_webhook(raw_body, signature)
    except ValueError as err:
        raise HTTPException(status_code=400, detail=str(err))

    tx = uow.billing.get_transaction_by_idempotency(event.idempotency_key)
    if tx and tx.status == PaymentStatus.SUCCEEDED:
        return {"status": "already_processed", "idempotency_key": event.idempotency_key}

    plan = await uow.billing.get_plan_by_code(event.plan_code)
    if not plan:
        raise HTTPException(status_code=404, detail="Plan not found")

    uow.users.ensure_user(event.user_id)
    sub = uow.billing.get_subscription(event.user_id)
    days = 365 if plan.code == PlanCode.PRO_ANNUAL else 30
    period_end = datetime.now(timezone.utc) + timedelta(days=days)

    if not sub:
        sub = Subscription(
            user_id=event.user_id,
            plan_id=plan.id,
            status=SubscriptionStatus.ACTIVE,
            provider_sub_id=event.provider_sub_id,
            current_period_end=period_end,
        )
        uow.session.add(sub)
        uow.session.flush()
    else:
        sub.plan_id = plan.id
        sub.status = SubscriptionStatus.ACTIVE
        sub.provider_sub_id = event.provider_sub_id
        sub.current_period_end = period_end

    if not tx:
        tx = PaymentTransaction(
            user_id=event.user_id,
            subscription_id=sub.id,
            plan_code=plan.code,
            amount_cents=plan.price_cents,
            status=PaymentStatus.SUCCEEDED,
            idempotency_key=event.idempotency_key,
            provider_payment_id=event.provider_payment_id,
        )
        uow.billing.add_transaction(tx)
    else:
        tx.subscription_id = sub.id
        tx.status = PaymentStatus.SUCCEEDED
        tx.provider_payment_id = event.provider_payment_id

    uow.activities.add(
        ActivityLog(user_id=event.user_id, event_type="SUBSCRIPTION_UPGRADED", payload={"plan": plan.code.value})
    )
    await uow.commit()
    return {"status": "processed", "plan_code": plan.code.value}
