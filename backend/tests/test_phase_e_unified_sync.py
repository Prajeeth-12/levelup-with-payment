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


async def test_task_study_folder_binding_graph_cluster_and_link_related(sync_client):
    # 1. Existing older note outside any task folder
    r_old = await sync_client.put(
        "/api/v1/vault/notes",
        json={
            "file_path": "Architecture/System_Design_Cache.md",
            "content": "---\ntags: [redis, caching]\n---\n# System Design Cache\nLRU and LFU eviction tradeoffs.\n",
        },
    )
    assert r_old.status_code == 200

    # 2. Create planned study task with 60m ETD -> auto vault_folder
    r_task = await sync_client.post(
        "/api/v1/tasks",
        json={
            "title": "Redis Caching Deep Dive",
            "priority": "HIGH",
            "estimated_minutes": 60,
        },
    )
    assert r_task.status_code == 201
    task = r_task.json()
    assert task["estimated_minutes"] == 60
    folder = task["vault_folder"]
    assert folder.startswith("Study/redis-caching-deep-dive-")

    # 3. Paste two notes inside that study folder (zero AI roundtrip)
    r_n1 = await sync_client.put(
        "/api/v1/vault/notes",
        json={
            "file_path": f"{folder}/01-eviction.md",
            "content": "# Eviction Notes\nRedis eviction uses LRU and LFU cache policies.\n",
        },
    )
    assert r_n1.status_code == 200
    n1 = r_n1.json()
    assert n1["task_id"] == task["id"]

    r_n2 = await sync_client.put(
        "/api/v1/vault/notes",
        json={
            "file_path": f"{folder}/02-code.md",
            "content": "# Cache Aside\nSee [[01-eviction]] for eviction rules.\n",
        },
    )
    assert r_n2.status_code == 200
    n2 = r_n2.json()
    assert n2["task_id"] == task["id"]

    # Task note_count reflects both notes
    r_tasks = await sync_client.get("/api/v1/tasks")
    listed = next(t for t in r_tasks.json() if t["id"] == task["id"])
    assert listed["note_count"] == 2

    # 4. Graph clusters both notes under the Task hub node
    r_graph = await sync_client.get("/api/v1/graph?mode=all")
    assert r_graph.status_code == 200
    g = r_graph.json()
    assert any(n["id"] == f"task:{task['id']}" and n["type"] == "task" for n in g["nodes"])
    assert any(
        l["source"] == f"note:{n1['id']}" and l["target"] == f"task:{task['id']}" and l["kind"] == "in_task_folder"
        for l in g["links"]
    )

    # 5. Link Related finds System Design Cache and persists wikilink edge
    r_rel = await sync_client.post(f"/api/v1/vault/notes/{n1['id']}/link-related")
    assert r_rel.status_code == 200
    rel_data = r_rel.json()
    assert "System Design Cache" in rel_data["added_links"]

    r_graph2 = await sync_client.get("/api/v1/graph?mode=all")
    assert any(
        l["source"] == f"note:{n1['id']}" and l["target"] == f"note:{r_old.json()['id']}" and l["kind"] == "wikilink"
        for l in r_graph2.json()["links"]
    )


async def test_gap_analysis_persists_in_sql_and_deletes(sync_client):
    resume_txt = b"Python FastAPI PostgreSQL Docker AWS S3 React developer with 3 years experience."
    r_run = await sync_client.post(
        "/api/v1/analyze-gap",
        files={"resume_file": ("my_cv.txt", io.BytesIO(resume_txt), "text/plain")},
        data={"jd_text": "Backend Python Engineer requiring FastAPI Kubernetes Redis", "hours_per_week": "12"},
    )
    assert r_run.status_code == 200
    body = r_run.json()
    assert body["id"]
    assert body["resume_name"] == "my_cv.txt"

    r_list = await sync_client.get("/api/v1/gap-analyses")
    assert r_list.status_code == 200
    runs = r_list.json()
    assert len(runs) >= 1
    found = next(item for item in runs if item["id"] == body["id"])
    assert found["result"]["learning_velocity"]["roadmap"] == body["learning_velocity"]["roadmap"]

    r_del = await sync_client.delete(f"/api/v1/gap-analyses/{body['id']}")
    assert r_del.status_code == 200
    assert all(item["id"] != body["id"] for item in (await sync_client.get("/api/v1/gap-analyses")).json())
