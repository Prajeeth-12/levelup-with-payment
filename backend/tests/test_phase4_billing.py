import hashlib
import hmac
import json
import pytest
from httpx import ASGITransport, AsyncClient


@pytest.fixture
async def billing_client(tmp_path, monkeypatch):
    from app.adapters.llm.provider import MockLLMProvider, get_llm_provider
    from app.core import database, security
    from app.core.database import UnitOfWork, create_engine_and_sessionmaker, init_db, seed_default_plans
    from app.main import app

    db_url = f"sqlite:///{tmp_path}/test_phase4.db"
    engine, session_factory = create_engine_and_sessionmaker(db_url)
    await init_db(engine)
    await seed_default_plans(session_factory)

    async def _override_uow():
        async with UnitOfWork(session_factory) as uow:
            yield uow

    monkeypatch.setattr(security.settings, "ENV", "development")
    monkeypatch.setattr(security.settings, "BYPASS_AUTH", True)
    monkeypatch.setattr(security.settings, "BILLING_ENABLED", True)
    monkeypatch.setattr(security.settings, "PAYMENT_GATEWAY", "mock")
    app.dependency_overrides[database.get_uow] = _override_uow
    app.dependency_overrides[get_llm_provider] = lambda: MockLLMProvider({"topic": "FastAPI", "questions": [{"q": "Test?"}]})

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        yield client, session_factory

    app.dependency_overrides.clear()
    engine.dispose()


@pytest.mark.asyncio
async def test_billing_plans_and_default_free_status(billing_client):
    client, _ = billing_client

    r_plans = await client.get("/api/v1/billing/plans")
    assert r_plans.status_code == 200
    codes = {p["code"] for p in r_plans.json()}
    assert codes == {"FREE", "PRO_MONTHLY", "PRO_ANNUAL"}

    r_status = await client.get("/api/v1/billing/status")
    assert r_status.status_code == 200
    data = r_status.json()
    assert data["plan_code"] == "FREE"
    assert data["monthly_gap_limit"] == 2
    assert data["max_active_roadmaps"] == 1
    assert data["ai_features_enabled"] is False


@pytest.mark.asyncio
async def test_free_quota_limit_blocks_third_gap_analysis(billing_client):
    from fastapi import HTTPException
    from app.core.database import UnitOfWork
    from app.core.quotas import QuotaGuard

    _, session_factory = billing_client
    async with UnitOfWork(session_factory) as uow:
        uow.users.ensure_user("dev-bypass-user")
        await QuotaGuard.consume_monthly_quota(uow, "dev-bypass-user", "gap_analysis")
        await QuotaGuard.consume_monthly_quota(uow, "dev-bypass-user", "gap_analysis")
        await uow.commit()

    with pytest.raises(HTTPException) as exc:
        async with UnitOfWork(session_factory) as uow:
            await QuotaGuard.consume_monthly_quota(uow, "dev-bypass-user", "gap_analysis")
    assert exc.value.status_code == 402


@pytest.mark.asyncio
async def test_free_roadmap_limit_and_pro_upgrade_webhook_idempotency(billing_client):
    client, session_factory = billing_client

    # 1st roadmap succeeds for Free user
    rm_payload = {
        "title": "Python Core",
        "target_role": "Backend",
        "phases": [{"title": "Basics", "tasks": ["Setup"]}],
    }
    r1 = await client.post("/api/v1/roadmaps/adopt", json=rm_payload)
    assert r1.status_code == 201

    # 2nd roadmap blocked for Free user (402 Payment Required)
    rm_payload["title"] = "System Design"
    r2 = await client.post("/api/v1/roadmaps/adopt", json=rm_payload)
    assert r2.status_code == 402

    # Pro-only AI Coach route blocked for Free user
    r_quiz_free = await client.post("/api/v1/ai-coach/diagnostic-quiz", json={"topic": "FastAPI"})
    assert r_quiz_free.status_code == 402

    # Start Pro Monthly checkout
    r_chk = await client.post(
        "/api/v1/billing/checkout",
        json={"plan_code": "PRO_MONTHLY"},
        headers={"Idempotency-Key": "chk_001"},
    )
    assert r_chk.status_code == 200
    checkout_data = r_chk.json()
    assert "checkout_url" in checkout_data

    # Invalid webhook signature rejected
    bad_wh = await client.post(
        "/api/v1/billing/webhook",
        content=b'{"event_id":"evt_1"}',
        headers={"X-Webhook-Signature": "invalid"},
    )
    assert bad_wh.status_code == 400

    # Valid signed webhook activates Pro subscription
    event_body = json.dumps({
        "event_id": "evt_1",
        "idempotency_key": "chk_001",
        "user_id": "dev-bypass-user",
        "plan_code": "PRO_MONTHLY",
        "provider_payment_id": "pay_mock_1",
        "provider_sub_id": "sub_mock_1",
        "status": "SUCCEEDED",
    }).encode()
    sig = hmac.new(b"mock_webhook_secret", event_body, hashlib.sha256).hexdigest()

    wh1 = await client.post("/api/v1/billing/webhook", content=event_body, headers={"X-Webhook-Signature": sig})
    assert wh1.status_code == 200
    assert wh1.json()["status"] == "processed"

    # Replaying same webhook is idempotent (no duplicate transaction)
    wh2 = await client.post("/api/v1/billing/webhook", content=event_body, headers={"X-Webhook-Signature": sig})
    assert wh2.status_code == 200
    assert wh2.json()["status"] == "already_processed"

    # Now Pro status is active -> 2nd roadmap & AI Coach route both succeed!
    r_status = await client.get("/api/v1/billing/status")
    assert r_status.json()["plan_code"] == "PRO_MONTHLY"
    assert r_status.json()["ai_features_enabled"] is True

    r2_pro = await client.post("/api/v1/roadmaps/adopt", json=rm_payload)
    assert r2_pro.status_code == 201

    r_quiz_pro = await client.post("/api/v1/ai-coach/diagnostic-quiz", json={"topic": "FastAPI"})
    assert r_quiz_pro.status_code == 200
