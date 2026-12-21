import io
import pytest
from httpx import ASGITransport, AsyncClient


@pytest.fixture
async def sync_client(tmp_path, monkeypatch):
    from app.adapters.storage.blob_store import MemoryBlobStore, get_blob_store
    from app.core import database, security
    from app.core.database import UnitOfWork, create_engine_and_sessionmaker, init_db, seed_default_plans
    from app.main import app

    db_url = f"sqlite:///{tmp_path}/test_phase_e.db"
    engine, session_factory = create_engine_and_sessionmaker(db_url)
    await init_db(engine)
    await seed_default_plans(session_factory)
    store = MemoryBlobStore()

    async def _override_uow():
        async with UnitOfWork(session_factory) as uow:
            yield uow

    monkeypatch.setattr(security.settings, "ENV", "development")
    monkeypatch.setattr(security.settings, "BYPASS_AUTH", True)
    app.dependency_overrides[database.get_uow] = _override_uow
    app.dependency_overrides[get_blob_store] = lambda: store

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        yield client

    app.dependency_overrides.clear()
    engine.dispose()


@pytest.mark.asyncio
async def test_unified_categories_skills_tasks_and_graph_sync(sync_client):
    r_cat = await sync_client.post(
        "/api/v1/skills/categories",
        json={"name": "Algorithms", "description": "Core DSA patterns"},
    )
    assert r_cat.status_code == 201
    cat_id = r_cat.json()["id"]

    r_skill = await sync_client.post(
        "/api/v1/skills",
        json={
            "name": "Dynamic Programming",
            "category": "Algorithms",
            "categoryId": cat_id,
            "subskills": ["1D DP", "2D Grid DP"],
        },
    )
    assert r_skill.status_code == 201
    skill = r_skill.json()
    assert skill["categoryId"] == cat_id
    assert skill["category"] == "Algorithms"

    r_patch = await sync_client.patch(
        f"/api/v1/skills/{skill['id']}",
        json={
            "subskills": [
                {"title": "1D DP", "done": True},
                {"title": "2D Grid DP", "done": True},
                {"title": "Bitmask DP", "done": False},
            ]
        },
    )
    assert r_patch.status_code == 200
    assert r_patch.json()["progress"] == 67

    # Create task using UI status alias NOT_STARTED -> coerced cleanly to TODO
    r_task = await sync_client.post(
        "/api/v1/tasks",
        json={"title": "Solve House Robber", "status": "NOT_STARTED", "priority": "HIGH", "skillId": skill["id"]},
    )
    assert r_task.status_code == 201
    assert r_task.json()["status"] == "TODO"
    assert r_task.json()["skillId"] == skill["id"]

    r_graph = await sync_client.get("/api/v1/graph?mode=all")
    assert r_graph.status_code == 200
    labels = {n["label"] for n in r_graph.json()["nodes"]}
    assert "Dynamic Programming" in labels


@pytest.mark.asyncio
async def test_vault_image_asset_upload_and_fetch_roundtrip(sync_client):
    png_bytes = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x02\x00\x00\x00\x90wS\xde"
    r_up = await sync_client.post(
        "/api/v1/vault/assets",
        files={"file": ("arch diagram.png", io.BytesIO(png_bytes), "image/png")},
    )
    assert r_up.status_code == 201
    payload = r_up.json()
    assert payload["url"].startswith("/api/v1/vault/assets/dev-bypass-user/")
    assert payload["markdown"].startswith("![arch-diagram](")

    r_get = await sync_client.get(payload["url"])
    assert r_get.status_code == 200
    assert r_get.content == png_bytes
    assert r_get.headers["content-type"] == "image/png"

    # Reject unsafe traversal
    r_bad = await sync_client.get("/api/v1/vault/assets/dev-bypass-user/../../secret.png")
    assert r_bad.status_code in (400, 404)
