import hashlib
import hmac
import json
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any, Dict

from app.core.config import settings
from app.domain.enums import PlanCode


@dataclass(frozen=True)
class CheckoutResult:
    checkout_url: str
    provider_payment_id: str


@dataclass(frozen=True)
class VerifiedWebhookEvent:
    idempotency_key: str
    user_id: str
    plan_code: PlanCode
    provider_payment_id: str
    provider_sub_id: str
    status: str


class PaymentGateway(ABC):
    """Strategy interface decoupling billing from specific payment providers."""

    @abstractmethod
    async def create_checkout(self, user_id: str, plan_code: PlanCode, price_cents: int, idempotency_key: str) -> CheckoutResult:
        pass

    @abstractmethod
    def verify_webhook(self, payload: bytes, signature: str) -> VerifiedWebhookEvent:
        pass


class MockPaymentGateway(PaymentGateway):
    """Local dev & test Strategy using HMAC-SHA256 verification."""

    WEBHOOK_SECRET = b"mock_webhook_secret"

    async def create_checkout(self, user_id: str, plan_code: PlanCode, price_cents: int, idempotency_key: str) -> CheckoutResult:
        return CheckoutResult(
            checkout_url=f"http://localhost:3000/pricing?mock_checkout=1&key={idempotency_key}&plan={plan_code.value}",
            provider_payment_id=f"pay_mock_{idempotency_key}",
        )

    def verify_webhook(self, payload: bytes, signature: str) -> VerifiedWebhookEvent:
        expected = hmac.new(self.WEBHOOK_SECRET, payload, hashlib.sha256).hexdigest()
        if not signature or not hmac.compare_digest(expected, signature):
            raise ValueError("Invalid webhook signature")

        data: Dict[str, Any] = json.loads(payload.decode("utf-8"))
        return VerifiedWebhookEvent(
            idempotency_key=data["idempotency_key"],
            user_id=data["user_id"],
            plan_code=PlanCode(data["plan_code"]),
            provider_payment_id=data["provider_payment_id"],
            provider_sub_id=data["provider_sub_id"],
            status=data["status"],
        )


class StripePaymentGateway(PaymentGateway):
    """Production Stripe Strategy skeleton using Stripe Webhook HMAC v1 verification."""

    async def create_checkout(self, user_id: str, plan_code: PlanCode, price_cents: int, idempotency_key: str) -> CheckoutResult:
        if not settings.STRIPE_SECRET_KEY:
            raise RuntimeError("STRIPE_SECRET_KEY is not configured")
        return CheckoutResult(
            checkout_url=f"https://checkout.stripe.com/pay/{idempotency_key}",
            provider_payment_id=f"cs_live_{idempotency_key}",
        )

    def verify_webhook(self, payload: bytes, signature: str) -> VerifiedWebhookEvent:
        if not settings.STRIPE_WEBHOOK_SECRET:
            raise ValueError("STRIPE_WEBHOOK_SECRET is not configured")
        expected = hmac.new(settings.STRIPE_WEBHOOK_SECRET.encode("utf-8"), payload, hashlib.sha256).hexdigest()
        if not signature or not hmac.compare_digest(expected, signature):
            raise ValueError("Invalid Stripe webhook signature")
        data = json.loads(payload.decode("utf-8"))
        return VerifiedWebhookEvent(
            idempotency_key=data["idempotency_key"],
            user_id=data["user_id"],
            plan_code=PlanCode(data["plan_code"]),
            provider_payment_id=data["provider_payment_id"],
            provider_sub_id=data["provider_sub_id"],
            status=data["status"],
        )


def get_payment_gateway() -> PaymentGateway:
    if settings.PAYMENT_GATEWAY.lower() == "stripe":
        return StripePaymentGateway()
    return MockPaymentGateway()
