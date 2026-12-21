import pytest
from httpx import ASGITransport, AsyncClient


@pytest.fixture
async def vault_client(tmp_path, monkeypatch):
    from app.adapters.storage.blob_store import MemoryBlobStore, get_blob_store
    from app.core import database, security
    from app.core.database import UnitOfWork, create_engine_and_sessionmaker, init_db, seed_default_plans
    from app.main import app

    db_url = f"sqlite:///{tmp_path}/test_phase_a.db"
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
        yield client, session_factory, store

    app.dependency_overrides.clear()
    engine.dispose()


def test_markdown_parser_extracts_frontmatter_links_tags_and_tasks():
    from app.domain.markdown_parser import parse_markdown

    raw = """---
skill: FastAPI
tags: [backend, python]
---
# FastAPI Async Guide

Use [[SQLAlchemy]] and [[Unit of Work|UoW]] for #dbms transactions.
- [ ] Write integration tests
- [x] Setup router
"""
    parsed = parse_markdown("Backend/FastAPI.md", raw)
    assert parsed.title == "FastAPI Async Guide"
    assert parsed.skill_name == "FastAPI"
    assert sorted(parsed.tags) == ["backend", "dbms", "python"]
    assert parsed.wikilinks == ["SQLAlchemy", "Unit of Work"]
    assert parsed.open_tasks == ["Write integration tests"]
    assert len(parsed.content_hash) == 64


@pytest.mark.asyncio
async def test_local_blob_store_roundtrip(tmp_path):
    from app.adapters.storage.blob_store import LocalBlobStore

    store = LocalBlobStore(tmp_path)
    store.put_object("vaults/u1/Test.md", b"# Hello")
    assert store.get_object("vaults/u1/Test.md") == b"# Hello"
    store.delete_object("vaults/u1/Test.md")
    assert store.get_object("vaults/u1/Test.md") is None


@pytest.mark.asyncio
async def test_vault_sync_incremental_links_and_prune(vault_client):
    client, _, store = vault_client

    # Initial sync of 2 linked notes
    r1 = await client.post(
        "/api/v1/vault/sync",
        json={
            "prune": True,
            "files": [
                {
                    "file_path": "Backend/FastAPI.md",
                    "content": "---\nskill: FastAPI\n---\n# FastAPI\nLinks to [[SQLAlchemy]] #api",
                },
                {
                    "file_path": "Backend/SQLAlchemy.md",
                    "content": "# SQLAlchemy\n3NF ORM models #dbms",
                },
            ],
        },
    )
    assert r1.status_code == 200
    assert r1.json() == {"added": 2, "updated": 0, "skipped": 0, "deleted": 0}
    assert store.get_object("vaults/dev-bypass-user/Backend/FastAPI.md") is not None

    # Re-sync unchanged -> skipped=2
    r2 = await client.post(
        "/api/v1/vault/sync",
        json={
            "prune": True,
            "files": [
                {
                    "file_path": "Backend/FastAPI.md",
                    "content": "---\nskill: FastAPI\n---\n# FastAPI\nLinks to [[SQLAlchemy]] #api",
                },
                {
                    "file_path": "Backend/SQLAlchemy.md",
                    "content": "# SQLAlchemy\n3NF ORM models #dbms",
                },
            ],
        },
    )
    assert r2.status_code == 200
    assert r2.json() == {"added": 0, "updated": 0, "skipped": 2, "deleted": 0}

    # Verify list & single note retrieval with resolved backlinks
    r_list = await client.get("/api/v1/vault/notes")
    assert r_list.status_code == 200
    notes = r_list.json()
    assert len(notes) == 2

    sqla_note = next(n for n in notes if n["title"] == "SQLAlchemy")
    r_detail = await client.get(f"/api/v1/vault/notes/{sqla_note['id']}")
    assert r_detail.status_code == 200
    detail = r_detail.json()
    assert "3NF ORM models" in detail["content"]
    assert len(detail["backlinks"]) == 1
    assert detail["backlinks"][0]["title"] == "FastAPI"

    # Prune deleted file
    r3 = await client.post(
        "/api/v1/vault/sync",
        json={
            "prune": True,
            "files": [
                {
                    "file_path": "Backend/FastAPI.md",
                    "content": "---\nskill: FastAPI\n---\n# FastAPI\nUpdated #api",
                }
            ],
        },
    )
    assert r3.status_code == 200
    assert r3.json() == {"added": 0, "updated": 1, "skipped": 0, "deleted": 1}
    assert store.get_object("vaults/dev-bypass-user/Backend/SQLAlchemy.md") is None


@pytest.mark.asyncio
async def test_free_tier_vault_note_limit_blocks_over_20(vault_client, monkeypatch):
    from app.core import config

    client, _, _ = vault_client
    files = [{"file_path": f"Notes/n{i}.md", "content": f"# Note {i}"} for i in range(21)]

    # When BILLING_ENABLED is False (default), 21+ notes are allowed freely
    monkeypatch.setattr(config.settings, "BILLING_ENABLED", False)
    res_open = await client.post("/api/v1/vault/sync", json={"prune": False, "files": files})
    assert res_open.status_code == 200

    # When BILLING_ENABLED is True, Free tier blocks > 20 notes with 402
    monkeypatch.setattr(config.settings, "BILLING_ENABLED", True)
    files2 = [{"file_path": f"Notes/extra_{i}.md", "content": f"# Extra {i}"} for i in range(2)]
    res_blocked = await client.post("/api/v1/vault/sync", json={"prune": False, "files": files2})
    assert res_blocked.status_code == 402
