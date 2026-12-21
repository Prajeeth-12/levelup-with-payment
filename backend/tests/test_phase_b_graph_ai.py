import io
import zipfile
import pytest
from httpx import ASGITransport, AsyncClient


@pytest.fixture
async def phase_b_client(tmp_path, monkeypatch):
    from app.adapters.llm.provider import MockLLMProvider, get_llm_provider
    from app.adapters.storage.blob_store import MemoryBlobStore, get_blob_store
    from app.core import database, security
    from app.core.database import UnitOfWork, create_engine_and_sessionmaker, init_db, seed_default_plans
    from app.domain.enums import PlanCode, SubscriptionStatus
    from app.domain.models import Subscription
    from app.main import app

    db_url = f"sqlite:///{tmp_path}/test_phase_b.db"
    engine, session_factory = create_engine_and_sessionmaker(db_url)
    await init_db(engine)
    await seed_default_plans(session_factory)
    store = MemoryBlobStore()
    mock_llm = MockLLMProvider({
        "topic": "FastAPI",
        "answer": "Based on your FastAPI note, use UnitOfWork for atomic writes.",
        "questions": [{"q": "Why use UnitOfWork?", "options": ["Atomicity", "CSS"], "answer_index": 0}],
    })

    async def _override_uow():
        async with UnitOfWork(session_factory) as uow:
            yield uow

    async def _upgrade_to_pro():
        async with UnitOfWork(session_factory) as uow:
            uow.users.ensure_user("dev-bypass-user")
            pro = await uow.billing.get_plan_by_code(PlanCode.PRO_MONTHLY)
            uow.session.add(
                Subscription(user_id="dev-bypass-user", plan_id=pro.id, status=SubscriptionStatus.ACTIVE)
            )
            await uow.commit()

    monkeypatch.setattr(security.settings, "ENV", "development")
    monkeypatch.setattr(security.settings, "BYPASS_AUTH", True)
    app.dependency_overrides[database.get_uow] = _override_uow
    app.dependency_overrides[get_blob_store] = lambda: store
    app.dependency_overrides[get_llm_provider] = lambda: mock_llm

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        yield client, _upgrade_to_pro

    app.dependency_overrides.clear()
    engine.dispose()


@pytest.mark.asyncio
async def test_graph_merges_skills_roadmaps_and_vault_notes(phase_b_client):
    client, _ = phase_b_client

    await client.post("/api/v1/skills", json={"name": "FastAPI", "category": "Backend"})
    await client.post(
        "/api/v1/roadmaps/adopt",
        json={"title": "Backend Path", "target_role": "Backend", "phases": [{"title": "API Core", "tasks": ["T1"]}]},
    )
    await client.post(
        "/api/v1/vault/sync",
        json={
            "files": [
                {"file_path": "FastAPI.md", "content": "---\nskill: FastAPI\n---\n# FastAPI\nSee [[SQL]]\n- [ ] Build router"},
                {"file_path": "SQL.md", "content": "# SQL\nJoins and indexes"},
            ]
        },
    )

    r_all = await client.get("/api/v1/graph?mode=all")
    assert r_all.status_code == 200
    data = r_all.json()
    node_types = {n["type"] for n in data["nodes"]}
    assert {"skill", "roadmap", "phase", "note"}.issubset(node_types)
    assert len(data["links"]) >= 3

    r_vault = await client.get("/api/v1/graph?mode=vault")
    assert r_vault.status_code == 200
    assert all(n["type"] == "note" for n in r_vault.json()["nodes"])


@pytest.mark.asyncio
async def test_vault_search_extract_tasks_and_zip_export(phase_b_client):
    client, _ = phase_b_client

    await client.put(
        "/api/v1/vault/notes",
        json={"file_path": "Systems/Caching.md", "content": "# Caching\nUse Redis LRU\n- [ ] Implement TTL cache"},
    )

    r_search = await client.get("/api/v1/vault/search?q=Redis")
    assert r_search.status_code == 200
    results = r_search.json()
    assert len(results) == 1
    note_id = results[0]["id"]

    r_extract = await client.post(f"/api/v1/vault/notes/{note_id}/extract-tasks")
    assert r_extract.status_code == 200
    assert r_extract.json()["created_count"] == 1

    r_tasks = await client.get("/api/v1/tasks")
    assert any(t["title"] == "Implement TTL cache" for t in r_tasks.json())

    r_zip = await client.get("/api/v1/vault/export")
    assert r_zip.status_code == 200
    zf = zipfile.ZipFile(io.BytesIO(r_zip.content))
    assert "Systems/Caching.md" in zf.namelist()


@pytest.mark.asyncio
async def test_vault_ai_quiz_and_ask_require_pro_and_ground_in_notes(phase_b_client, monkeypatch):
    from app.core import config

    client, upgrade_to_pro = phase_b_client

    await client.put(
        "/api/v1/vault/notes",
        json={"file_path": "FastAPI.md", "content": "# FastAPI\nUse UnitOfWork for transactions."},
    )
    notes = (await client.get("/api/v1/vault/notes")).json()
    note_id = notes[0]["id"]

    # When BILLING_ENABLED is False, Vault AI endpoints work openly and billing returns 404
    monkeypatch.setattr(config.settings, "BILLING_ENABLED", False)
    assert (await client.get("/api/v1/billing/plans")).status_code == 404
    assert (await client.post("/api/v1/ai-coach/vault-quiz", json={"note_id": note_id})).status_code == 200

    # When BILLING_ENABLED is True, Free user is blocked with 402
    monkeypatch.setattr(config.settings, "BILLING_ENABLED", True)
    assert (await client.post("/api/v1/ai-coach/vault-quiz", json={"note_id": note_id})).status_code == 402
    assert (await client.post("/api/v1/ai-coach/vault-ask", json={"question": "How do transactions work?"})).status_code == 402

    # Pro user succeeds with cited note
    await upgrade_to_pro()
    r_quiz = await client.post("/api/v1/ai-coach/vault-quiz", json={"note_id": note_id})
    assert r_quiz.status_code == 200
    assert r_quiz.json()["source_note"]["title"] == "FastAPI"

    r_ask = await client.post("/api/v1/ai-coach/vault-ask", json={"question": "UnitOfWork"})
    assert r_ask.status_code == 200
    assert "FastAPI.md" in [c["file_path"] for c in r_ask.json()["citations"]]
