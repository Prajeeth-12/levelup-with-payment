import json
import pytest
from httpx import ASGITransport, AsyncClient


@pytest.fixture
async def chat_client(tmp_path, monkeypatch):
    from app.adapters.storage.blob_store import MemoryBlobStore, get_blob_store
    from app.core import database, security
    from app.core.database import UnitOfWork, create_engine_and_sessionmaker, init_db, seed_default_plans
    from app.main import app
    from app.services import chat_agent

    db_url = f"sqlite:///{tmp_path}/test_phase_c_chat.db"
    engine, session_factory = create_engine_and_sessionmaker(db_url)
    await init_db(engine)
    await seed_default_plans(session_factory)
    store = MemoryBlobStore()

    async def _override_uow():
        async with UnitOfWork(session_factory) as uow:
            yield uow

    monkeypatch.setattr(security.settings, "ENV", "development")
    monkeypatch.setattr(security.settings, "BYPASS_AUTH", True)
    # Deterministic fallback mode (no external LLM calls needed in unit tests)
    monkeypatch.setattr(chat_agent, "get_client", lambda: None)

    app.dependency_overrides[database.get_uow] = _override_uow
    app.dependency_overrides[get_blob_store] = lambda: store

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        yield client

    app.dependency_overrides.clear()
    engine.dispose()


@pytest.mark.asyncio
async def test_chat_grounds_with_vault_notes_and_current_page(chat_client):
    await chat_client.put(
        "/api/v1/vault/notes",
        json={
            "file_path": "Architecture/EventBus.md",
            "content": "# Event Bus\nUse idempotency keys and dead-letter queues for retries.",
        },
    )

    resp = await chat_client.post(
        "/ai/chat",
        json={
            "messages": [{"role": "user", "content": "Summarize this page and my notes"}],
            "context": {
                "includePageContext": True,
                "currentPage": {"route": "/graph", "name": "graph", "label": "Graph & Vault"},
                "trackedSkills": [{"name": "Distributed Systems", "progress": 60}],
                "tasks": [{"title": "Review EventBus.md", "priority": "HIGH", "status": "IN_PROGRESS"}],
            },
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert "Graph & Vault" in body["reply"]
    assert "Event Bus" in body["reply"] or "EventBus.md" in body["reply"]


@pytest.mark.asyncio
async def test_chat_stream_emits_sse_and_respects_context_toggle(chat_client):
    await chat_client.put(
        "/api/v1/vault/notes",
        json={"file_path": "HiddenNote.md", "content": "# Secret Draft\nShould only appear when page context is shared."},
    )

    resp = await chat_client.post(
        "/ai/chat/stream",
        json={
            "messages": [{"role": "user", "content": "Summarize this page"}],
            "context": {
                "includePageContext": False,
                "currentPage": {"route": "/tasks", "name": "tasks", "label": "Tasks"},
            },
        },
    )
    assert resp.status_code == 200
    events = [
        json.loads(line[6:])
        for line in resp.text.splitlines()
        if line.startswith("data: ")
    ]
    token_text = "".join(e.get("content", "") for e in events if e.get("type") == "token")
    assert any(e.get("type") == "done" for e in events)
    assert "HiddenNote.md" not in token_text
    assert "Secret Draft" not in token_text
