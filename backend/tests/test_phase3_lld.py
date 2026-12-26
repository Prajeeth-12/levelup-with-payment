import pytest
from httpx import ASGITransport, AsyncClient


@pytest.fixture
async def api_client(tmp_path, monkeypatch):
    from app.core import database, security
    from app.core.database import UnitOfWork, create_engine_and_sessionmaker, init_db
    from app.main import app

    db_url = f"sqlite:///{tmp_path}/test_phase3.db"
    engine, session_factory = create_engine_and_sessionmaker(db_url)
    await init_db(engine)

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
async def test_llm_strategy_mock_provider():
    from app.adapters.llm.provider import LLMProvider, MockLLMProvider

    provider: LLMProvider = MockLLMProvider({"ok": True})
    res = await provider.generate_json("sys", "user")
    assert res == {"ok": True}


@pytest.mark.asyncio
async def test_domain_event_bus_publishes_to_subscribers():
    from app.core.events import DomainEventBus, TaskCompletedEvent

    bus = DomainEventBus()
    received = []
    bus.subscribe(TaskCompletedEvent, lambda evt: received.append(evt.task_id))
    bus.publish(TaskCompletedEvent(user_id="u1", task_id="t1"))
    assert received == ["t1"]


@pytest.mark.asyncio
async def test_adopt_roadmap_usecase_is_atomic(api_client):
    from app.core.database import UnitOfWork
    from app.core.events import DomainEventBus
    from app.domain.models import User
    from app.modules.roadmaps.use_cases import AdoptRoadmapUseCase

    _, session_factory = api_client
    async with UnitOfWork(session_factory) as uow:
        uow.users.add(User(id="u1", email="u1@example.com", username="u1"))
        await uow.commit()

    payload = {
        "title": "Backend Python Track",
        "target_role": "Backend Engineer",
        "match_score": 68.5,
        "missing_skills": ["FastAPI", "PostgreSQL"],
        "phases": [
            {"title": "Phase 1: FastAPI Core", "estimated_hours": 12, "tasks": ["Build REST API", "Add Pydantic DTOs"]},
            {"title": "Phase 2: SQL & Indexes", "estimated_hours": 10, "tasks": ["Design 3NF schema"]},
        ],
    }

    async with UnitOfWork(session_factory) as uow:
        uc = AdoptRoadmapUseCase(uow, DomainEventBus())
        rm = await uc.execute("u1", payload)
        assert rm.title == "Backend Python Track"
        assert len(rm.phases) == 2

    async with UnitOfWork(session_factory) as uow:
        skills = uow.skills.list_with_details("u1")
        tasks = uow.tasks.list_by_user("u1")
        assert len(skills) == 2
        assert len(tasks) == 3


@pytest.mark.asyncio
async def test_v1_skills_tasks_goals_and_rollup(api_client):
    client, session_factory = api_client

    # Create profile
    r_prof = await client.post(
        "/api/v1/profiles/me",
        json={"name": "Alex", "target_role": "Backend Engineer", "hours_per_week": 12, "learning_pace": "medium"},
    )
    assert r_prof.status_code == 200
    assert r_prof.json()["name"] == "Alex"

    # Create skill with 2 subskills
    r_skill = await client.post(
        "/api/v1/skills",
        json={"name": "SQLAlchemy", "category": "Backend", "subskills": ["ORM Models", "Unit of Work"]},
    )
    assert r_skill.status_code == 201
    skill_data = r_skill.json()
    assert len(skill_data["subskills"]) == 2
    sub0_id = skill_data["subskills"][0]["id"]

    # Toggle 1 subskill -> progress rolls up to 50%
    r_toggle = await client.patch(f"/api/v1/skills/{skill_data['id']}/subskills/{sub0_id}", json={"is_done": True})
    assert r_toggle.status_code == 200
    assert r_toggle.json()["progress"] == 50

    # Create task & mark COMPLETED -> records ActivityLog via Observer
    r_task = await client.post("/api/v1/tasks", json={"title": "Write UoW tests", "user_skill_id": skill_data["id"]})
    assert r_task.status_code == 201
    task_id = r_task.json()["id"]

    r_done = await client.patch(f"/api/v1/tasks/{task_id}", json={"status": "COMPLETED"})
    assert r_done.status_code == 200
    assert r_done.json()["status"] == "COMPLETED"
    assert r_done.json()["completed_at"] is not None

    from app.core.database import UnitOfWork
    async with UnitOfWork(session_factory) as uow:
        logs = uow.activities.list_recent("dev-bypass-user")
        assert any(log.event_type == "TASK_COMPLETED" for log in logs)

    # Goals CRUD
    r_goal = await client.post("/api/v1/goals", json={"title": "Master Backend LLD", "target_role": "Backend Engineer"})
    assert r_goal.status_code == 201
    r_goals = await client.get("/api/v1/goals")
    assert r_goals.status_code == 200
    assert len(r_goals.json()) == 1


@pytest.mark.asyncio
async def test_adopt_roadmap_rolls_back_all_tables_on_failure(api_client, monkeypatch):
    from app.core.database import UnitOfWork
    from app.core.events import DomainEventBus
    from app.domain.models import User
    from app.modules.roadmaps.use_cases import AdoptRoadmapUseCase

    _, session_factory = api_client
    async with UnitOfWork(session_factory) as uow:
        uow.users.add(User(id="u_fail", email="fail@example.com", username="u_fail"))
        await uow.commit()

    async def _broken_commit():
        raise RuntimeError("simulated DB failure")

    payload = {
        "title": "Rollback Test",
        "target_role": "Backend",
        "missing_skills": ["Docker"],
        "phases": [{"title": "Phase 1", "tasks": ["Task A"]}],
    }

    with pytest.raises(RuntimeError):
        async with UnitOfWork(session_factory) as uow:
            monkeypatch.setattr(uow, "commit", _broken_commit)
            await AdoptRoadmapUseCase(uow, DomainEventBus()).execute("u_fail", payload)

    async with UnitOfWork(session_factory) as uow:
        assert uow.roadmaps.list_by_user("u_fail") == []
        assert uow.skills.list_with_details("u_fail") == []
        assert uow.tasks.list_by_user("u_fail") == []


@pytest.mark.asyncio
async def test_unified_sql_profile_and_roadmap_phase_progress(api_client):
    client, _ = api_client

    r_prof = await client.post(
        "/api/v1/profiles/me",
        json={
            "name": "Priya",
            "education": "Bachelor's Degree",
            "skills": ["Python", "FastAPI"],
            "interests": ["Backend", "Cloud"],
            "goals": "Cloud Backend Engineer",
        },
    )
    assert r_prof.status_code == 200
    assert r_prof.json()["education"] == "Bachelor's Degree"
    assert r_prof.json()["skills"] == ["Python", "FastAPI"]
    assert r_prof.json()["target_role"] == "Cloud Backend Engineer"

    r_adopt = await client.post(
        "/api/v1/adopt-roadmap",
        json={
            "roadmap_title": "AWS Backend Track",
            "gap_analysis": {
                "match_percentage": 60,
                "job_readiness_score": 65,
                "matched_skills": ["Python"],
                "missing_skills": ["Docker", "PostgreSQL"],
                "learning_velocity": {
                    "weeks_to_readiness": 4,
                    "roadmap": [
                        {"phase": "Phase 1: Containers", "skills": ["Docker"], "skill_details": [{"name": "Docker", "hours": 8}]},
                        {"phase": "Phase 2: RDS SQL", "skills": ["PostgreSQL"], "skill_details": [{"name": "PostgreSQL", "hours": 10}]},
                    ],
                },
            },
        },
    )
    assert r_adopt.status_code == 200
    rm_id = r_adopt.json()["roadmap_id"]

    r_toggle = await client.patch(f"/api/v1/roadmaps/{rm_id}/phases/0", json={"status": "completed"})
    assert r_toggle.status_code == 200
    data = r_toggle.json()
    assert data["progress"]["completed_phases"] == 1
    assert data["progress"]["completion_percentage"] == 50
    assert data["learning_roadmap"]["roadmap"][0]["status"] == "completed"
