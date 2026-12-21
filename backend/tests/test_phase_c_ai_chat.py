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


def test_build_llm_messages_strips_images_when_text_only_and_serializes_tools():
    from types import SimpleNamespace
    from app.services.chat_agent import _build_llm_messages, _select_chat_model, _serialize_tool_msg

    msgs = [{"role": "user", "content": "Review diagram", "image": "data:image/png;base64,AAA"}]
    text_only_built = _build_llm_messages(msgs, {}, allow_images=False)
    assert isinstance(text_only_built[1]["content"], str)
    assert "text-only" in text_only_built[1]["content"]

    multimodal_built = _build_llm_messages(msgs, {}, allow_images=True)
    assert isinstance(multimodal_built[1]["content"], list)

    assert _select_chat_model({"model": "openai/gpt-oss-120b", "vision_model": None}, msgs) == "openai/gpt-oss-120b"
    assert _select_chat_model({"model": "openai/gpt-oss-120b", "vision_model": "vision-m"}, msgs) == "vision-m"

    raw_msg = SimpleNamespace(
        content=None,
        tool_calls=[
            SimpleNamespace(
                id="call_1",
                function=SimpleNamespace(name="create_task", arguments='{"title":"Test"}'),
            )
        ],
    )
    serialized = _serialize_tool_msg(raw_msg)
    assert serialized["role"] == "assistant"
    assert serialized["content"] == ""
    assert serialized["tool_calls"][0]["function"]["name"] == "create_task"


@pytest.mark.asyncio
async def test_chat_history_roundtrip_and_db_context_hydration(chat_client):
    r_put = await chat_client.put(
        "/api/v1/chat/history",
        json={"messages": [{"id": "m1", "role": "user", "content": "Review SQL joins"}]},
    )
    assert r_put.status_code == 200
    assert r_put.json()["saved"] == 1

    r_get = await chat_client.get("/api/v1/chat/history")
    assert r_get.status_code == 200
    assert r_get.json()["messages"][0]["content"] == "Review SQL joins"

    # Hydrate DB task even when frontend passes empty context.tasks
    r_task = await chat_client.post("/api/v1/tasks", json={"title": "Review DB Indexing", "priority": "HIGH", "status": "TODO"})
    assert r_task.status_code == 201
    r_chat = await chat_client.post(
        "/ai/chat",
        json={"messages": [{"role": "user", "content": "Summarize this page"}], "context": {"includePageContext": True}},
    )
    assert r_chat.status_code == 200
    assert "Review DB Indexing" in r_chat.json()["reply"]
