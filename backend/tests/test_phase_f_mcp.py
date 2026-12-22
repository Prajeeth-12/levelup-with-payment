import json
import pytest
from httpx import ASGITransport, AsyncClient


@pytest.fixture
async def mcp_client(tmp_path, monkeypatch):
    from app.adapters.storage import blob_store as blob_mod
    from app.adapters.storage.blob_store import MemoryBlobStore
    from app.core import database, security
    from app.core.database import UnitOfWork, create_engine_and_sessionmaker, init_db, seed_default_plans
    from app.main import app

    db_url = f"sqlite:///{tmp_path}/test_mcp.db"
    engine, session_factory = create_engine_and_sessionmaker(db_url)
    await init_db(engine)
    await seed_default_plans(session_factory)
    store = MemoryBlobStore()

    async def _override_uow():
        async with UnitOfWork(session_factory) as uow:
            yield uow

    monkeypatch.setattr(database, "SessionLocal", session_factory)
    monkeypatch.setattr(security.settings, "ENV", "development")
    monkeypatch.setattr(security.settings, "BYPASS_AUTH", True)
    monkeypatch.setattr(blob_mod, "get_blob_store", lambda: store)
    app.dependency_overrides[database.get_uow] = _override_uow

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        yield client

    app.dependency_overrides.clear()
    engine.dispose()


@pytest.mark.asyncio
async def test_mcp_key_lifecycle_and_streamable_http_tools(mcp_client):
    from app.modules.mcp.server import mcp_server

    async with mcp_server.session_manager.run():
        await _run_mcp_flow(mcp_client)


async def _run_mcp_flow(mcp_client):
    # 1. Create scoped MCP API key
    r_create = await mcp_client.post("/api/v1/mcp/keys", json={"name": "Gemini CLI"})
    assert r_create.status_code == 201
    created = r_create.json()
    raw_token = created["token"]
    assert raw_token.startswith("lup_mcp_")

    r_list = await mcp_client.get("/api/v1/mcp/keys")
    assert r_list.status_code == 200
    assert len(r_list.json()["keys"]) == 1

    # 2. Reject invalid MCP Bearer token when bypass is evaluated
    r_bad = await mcp_client.post(
        "/mcp",
        headers={"Authorization": "Bearer lup_mcp_invalid", "Accept": "application/json, text/event-stream"},
        json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
    )
    assert r_bad.status_code == 401

    # 3. Valid MCP Bearer token initializes and lists tools + creates/reads note
    headers = {
        "Authorization": f"Bearer {raw_token}",
        "Accept": "application/json, text/event-stream",
    }
    r_init = await mcp_client.post(
        "/mcp",
        headers=headers,
        json={
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {
                "protocolVersion": "2025-03-26",
                "capabilities": {},
                "clientInfo": {"name": "google-gemini-test", "version": "1.0"},
            },
        },
    )
    assert r_init.status_code == 200

    r_tools = await mcp_client.post(
        "/mcp",
        headers=headers,
        json={"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
    )
    assert r_tools.status_code == 200
    tool_names = [t["name"] for t in r_tools.json()["result"]["tools"]]
    assert "levelup_search_notes" in tool_names
    assert "levelup_save_note" in tool_names
    assert "levelup_create_task" in tool_names
    assert "levelup_update_task_status" in tool_names

    # Call levelup_create_task -> levelup_save_note -> levelup_read_note via MCP JSON-RPC
    r_task = await mcp_client.post(
        "/mcp",
        headers=headers,
        json={
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {
                "name": "levelup_create_task",
                "arguments": {"params": {"title": "MCP Study Session", "estimated_minutes": 45}},
            },
        },
    )
    assert r_task.status_code == 200
    task_out = json.loads(r_task.json()["result"]["content"][0]["text"])
    folder = task_out["vault_folder"]
    assert folder.startswith("Study/mcp-study-session-")

    r_save = await mcp_client.post(
        "/mcp",
        headers=headers,
        json={
            "jsonrpc": "2.0",
            "id": 4,
            "method": "tools/call",
            "params": {
                "name": "levelup_save_note",
                "arguments": {"params": {"file_path": f"{folder}/intro.md", "content": "# MCP Intro\nConnected via Google Custom MCP.\n"}},
            },
        },
    )
    assert r_save.status_code == 200
    save_out = json.loads(r_save.json()["result"]["content"][0]["text"])
    assert save_out["note"]["task_id"] == task_out["id"]

    # Check off the task via levelup_update_task_status by title
    r_done = await mcp_client.post(
        "/mcp",
        headers=headers,
        json={
            "jsonrpc": "2.0",
            "id": 5,
            "method": "tools/call",
            "params": {
                "name": "levelup_update_task_status",
                "arguments": {"params": {"task_id_or_title": "MCP Study Session", "status": "COMPLETED"}},
            },
        },
    )
    assert r_done.status_code == 200
    done_out = json.loads(r_done.json()["result"]["content"][0]["text"])
    assert done_out["status"] == "COMPLETED"
    assert done_out["completed_at"] is not None

    # 4. Revoke key and verify access is blocked immediately
    r_del = await mcp_client.delete(f"/api/v1/mcp/keys/{created['id']}")
    assert r_del.status_code == 200

    r_revoked = await mcp_client.post(
        "/mcp",
        headers=headers,
        json={"jsonrpc": "2.0", "id": 5, "method": "tools/list"},
    )
    assert r_revoked.status_code == 401
