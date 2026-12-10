import pytest
from httpx import ASGITransport, AsyncClient


@pytest.fixture
async def portfolio_client(tmp_path, monkeypatch):
    from app.core import database, security
    from app.core.database import UnitOfWork, create_engine_and_sessionmaker, init_db, seed_default_plans
    from app.main import app

    db_url = f"sqlite:///{tmp_path}/test_phase5.db"
    engine, session_factory = create_engine_and_sessionmaker(db_url)
    await init_db(engine)
    await seed_default_plans(session_factory)

    async def _override_uow():
        async with UnitOfWork(session_factory) as uow:
            yield uow

    monkeypatch.setattr(security.settings, "ENV", "development")
    monkeypatch.setattr(security.settings, "BYPASS_AUTH", True)
    app.dependency_overrides[database.get_uow] = _override_uow

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        yield client, session_factory

    app.dependency_overrides.clear()
    engine.dispose()


@pytest.mark.asyncio
async def test_public_portfolio_exposes_only_public_projects(portfolio_client):
    client, _ = portfolio_client

    r_pub = await client.post(
        "/api/v1/portfolio/projects",
        json={"title": "Async Task Queue", "summary": "Built with FastAPI", "is_public": True},
    )
    assert r_pub.status_code == 201

    r_priv = await client.post(
        "/api/v1/portfolio/projects",
        json={"title": "Private Draft", "summary": "WIP", "is_public": False},
    )
    assert r_priv.status_code == 201

    # Unauthenticated request to /api/v1/u/dev-bypass-user works and hides private drafts
    r_view = await client.get("/api/v1/u/dev-bypass-user", headers={})
    assert r_view.status_code == 200
    data = r_view.json()
    titles = [p["title"] for p in data["projects"]]
    assert titles == ["Async Task Queue"]

    r_missing = await client.get("/api/v1/u/nonexistent-user-xyz")
    assert r_missing.status_code == 404
