import json
import pytest
from httpx import ASGITransport, AsyncClient


@pytest.fixture
async def mcp_client(tmp_path, monkeypatch):
    from app.adapters.storage import blob_store as blob_mod
    from app.adapters.storage.blob_store import MemoryBlobStore
    from app.core import database, security
    from app.core.database import UnitOfWork, create_engine_and_sessionmaker, init_db
    from app.main import app

    db_url = f"sqlite:///{tmp_path}/test_mcp.db"
    engine, session_factory = create_engine_and_sessionmaker(db_url)
    await init_db(engine)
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
        await _run_mcp_oauth2_flow(mcp_client)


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
                "arguments": {
                    "params": {
                        "file_path": f"{folder}/intro.md",
                        "content": "# MCP Intro\nConnected via Google Custom MCP.\n",
                        "source_url": "https://leetcode.com/problems/lru-cache/",
                    }
                },
            },
        },
    )
    assert r_save.status_code == 200
    save_out = json.loads(r_save.json()["result"]["content"][0]["text"])
    assert save_out["note"]["task_id"] == task_out["id"]
    assert save_out["note"]["source_url"] == "https://leetcode.com/problems/lru-cache/"

    r_read = await mcp_client.post(
        "/mcp",
        headers=headers,
        json={
            "jsonrpc": "2.0",
            "id": 41,
            "method": "tools/call",
            "params": {
                "name": "levelup_read_note",
                "arguments": {"params": {"file_path_or_title": f"{folder}/intro.md"}},
            },
        },
    )
    assert r_read.status_code == 200
    read_out = json.loads(r_read.json()["result"]["content"][0]["text"])
    assert read_out["source_url"] == "https://leetcode.com/problems/lru-cache/"
    assert "source_url: https://leetcode.com/problems/lru-cache/" in read_out["content"]

    r_bad_url = await mcp_client.post(
        "/mcp",
        headers=headers,
        json={
            "jsonrpc": "2.0",
            "id": 42,
            "method": "tools/call",
            "params": {
                "name": "levelup_save_note",
                "arguments": {
                    "params": {
                        "file_path": f"{folder}/xss.md",
                        "content": "# Bad\n",
                        "source_url": "javascript:alert(1)",
                    }
                },
            },
        },
    )
    assert r_bad_url.status_code == 200
    assert r_bad_url.json()["result"].get("isError") is True

    r_rest_bad = await mcp_client.put(
        "/api/v1/vault/notes",
        json={"file_path": "Bad/xss.md", "content": "# Bad", "source_url": "javascript:alert(1)"},
    )
    assert r_rest_bad.status_code == 422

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
    assert "resource_metadata=" in r_revoked.headers.get("www-authenticate", "")


async def _run_mcp_oauth2_flow(mcp_client):
    import base64
    import hashlib
    from urllib.parse import parse_qs, urlparse

    # 1. Unauthenticated request returns 401 with RFC 9728 resource_metadata challenge
    r_unauth = await mcp_client.post(
        "/mcp",
        headers={"Accept": "application/json, text/event-stream", "X-Forwarded-Proto": "https", "X-Forwarded-Host": "api.levelup.example.com"},
        json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
    )
    assert r_unauth.status_code == 401
    assert 'https://api.levelup.example.com/.well-known/oauth-protected-resource' in r_unauth.headers["www-authenticate"]

    # 2. Metadata discovery endpoints resolve external HTTPS origin cleanly
    r_prm = await mcp_client.get(
        "/.well-known/oauth-protected-resource",
        headers={"X-Forwarded-Proto": "https", "X-Forwarded-Host": "api.levelup.example.com"},
    )
    assert r_prm.status_code == 200
    assert r_prm.json()["resource"] == "https://api.levelup.example.com/mcp"

    r_asm = await mcp_client.get(
        "/.well-known/oauth-authorization-server",
        headers={"X-Forwarded-Proto": "https", "X-Forwarded-Host": "api.levelup.example.com"},
    )
    assert r_asm.status_code == 200
    meta = r_asm.json()
    assert meta["authorization_endpoint"] == "https://api.levelup.example.com/mcp/oauth/authorize"
    assert meta["token_endpoint"] == "https://api.levelup.example.com/mcp/oauth/token"
    assert meta["registration_endpoint"] == "https://api.levelup.example.com/mcp/oauth/register"

    # 3. Dynamic Client Registration (DCR)
    redirect_uri = "https://gemini.google.com/oauth/callback"
    r_dcr = await mcp_client.post(
        "/mcp/oauth/register",
        json={"client_name": "Gemini Chrome", "redirect_uris": [redirect_uri]},
    )
    assert r_dcr.status_code == 201
    client_id = r_dcr.json()["client_id"]

    # 4. PKCE S256 authorize + approve
    verifier = "verifier_levelup_test_1234567890"
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode("ascii")).digest()).rstrip(b"=").decode("ascii")

    r_page = await mcp_client.get(
        "/mcp/oauth/authorize",
        params={
            "client_id": client_id,
            "redirect_uri": redirect_uri,
            "response_type": "code",
            "code_challenge": challenge,
            "code_challenge_method": "S256",
            "state": "xyz123",
        },
    )
    assert r_page.status_code == 200
    assert "Connect Gemini Chrome" in r_page.text

    r_approve = await mcp_client.post(
        "/mcp/oauth/authorize/approve",
        data={
            "client_id": client_id,
            "redirect_uri": redirect_uri,
            "code_challenge": challenge,
            "state": "xyz123",
            "scope": "mcp:tools",
        },
        follow_redirects=False,
    )
    assert r_approve.status_code == 302
    loc = urlparse(r_approve.headers["location"])
    qs = parse_qs(loc.query)
    assert qs["state"][0] == "xyz123"
    auth_code = qs["code"][0]

    # 5. PKCE token exchange fails on wrong verifier, succeeds on matching verifier
    r_bad_pkce = await mcp_client.post(
        "/mcp/oauth/token",
        data={
            "grant_type": "authorization_code",
            "code": auth_code,
            "client_id": client_id,
            "redirect_uri": redirect_uri,
            "code_verifier": "wrong_verifier",
        },
    )
    assert r_bad_pkce.status_code == 400

    r_tok = await mcp_client.post(
        "/mcp/oauth/token",
        data={
            "grant_type": "authorization_code",
            "code": auth_code,
            "client_id": client_id,
            "redirect_uri": redirect_uri,
            "code_verifier": verifier,
        },
    )
    assert r_tok.status_code == 200
    access_token = r_tok.json()["access_token"]
    assert access_token.startswith("lup_mcp_")

    # 6. Authorized request works on /mcp using the OAuth-issued token
    r_tools = await mcp_client.post(
        "/mcp",
        headers={"Authorization": f"Bearer {access_token}", "Accept": "application/json, text/event-stream"},
        json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
    )
    assert r_tools.status_code == 200
    assert any(t["name"] == "levelup_list_notes" for t in r_tools.json()["result"]["tools"])
