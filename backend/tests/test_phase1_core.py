import pytest
from fastapi import HTTPException
from pydantic import ValidationError


def test_settings_typed_defaults(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("PAYMENT_GATEWAY", raising=False)
    from app.core.config import Settings

    s = Settings(_env_file=None)
    assert s.PROJECT_NAME == "LevelUP"
    assert s.DATABASE_URL.startswith("sqlite+aiosqlite:///")
    assert s.PAYMENT_GATEWAY == "mock"
    assert "http://localhost:3000" in s.cors_origins


@pytest.mark.asyncio
async def test_security_rejects_missing_token_when_bypass_off(monkeypatch):
    from app.core import security

    monkeypatch.setattr(security.settings, "BYPASS_AUTH", False)
    with pytest.raises(HTTPException) as exc:
        await security.get_current_user(authorization=None)
    assert exc.value.status_code == 401


@pytest.mark.asyncio
async def test_security_bypass_returns_dev_user_in_dev(monkeypatch):
    from app.core import security
    from app.domain.enums import AccountRole

    monkeypatch.setattr(security.settings, "ENV", "development")
    monkeypatch.setattr(security.settings, "BYPASS_AUTH", True)
    user = await security.get_current_user(authorization=None)
    assert user.uid == "dev-bypass-user"
    assert user.role == AccountRole.USER


def test_require_admin_blocks_regular_user():
    from app.core.security import AuthUser, require_admin
    from app.domain.enums import AccountRole

    regular = AuthUser(uid="u1", role=AccountRole.USER)
    with pytest.raises(HTTPException) as exc:
        require_admin(regular)
    assert exc.value.status_code == 403

    admin = AuthUser(uid="a1", role=AccountRole.ADMIN)
    assert require_admin(admin).uid == "a1"


def test_learner_profile_validation():
    from app.modules.profiles.schemas import LearnerProfileIn

    valid = LearnerProfileIn(
        name="Alex",
        target_role="Backend Engineer",
        hours_per_week=12,
        learning_pace="medium",
        skills=["Python", "SQL"],
    )
    assert valid.hours_per_week == 12

    with pytest.raises(ValidationError):
        LearnerProfileIn(
            name="  ",
            target_role="Backend Engineer",
            hours_per_week=100,
            learning_pace="medium",
        )


@pytest.mark.asyncio
async def test_app_health_and_root():
    from httpx import ASGITransport, AsyncClient
    from app.main import app

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        r_health = await client.get("/health")
        assert r_health.status_code == 200
        assert r_health.json() == {"status": "healthy"}

        r_root = await client.get("/")
        assert r_root.status_code == 200
        assert r_root.json()["status"] == "running"


@pytest.mark.asyncio
async def test_legacy_auth_wrapper_delegates(monkeypatch):
    from app.core import security
    from app.utils.auth import verify_firebase_token

    monkeypatch.setattr(security.settings, "ENV", "development")
    monkeypatch.setattr(security.settings, "BYPASS_AUTH", True)
    uid = await verify_firebase_token(authorization=None)
    assert uid == "dev-bypass-user"
