import pytest
from sqlalchemy.exc import IntegrityError


@pytest.fixture
async def uow_factory(tmp_path):
    from app.core.database import create_engine_and_sessionmaker, init_db

    db_url = f"sqlite:///{tmp_path}/test_phase2.db"
    engine, session_factory = create_engine_and_sessionmaker(db_url)
    await init_db(engine)
    yield session_factory
    engine.dispose()


@pytest.mark.asyncio
async def test_partial_unique_index_only_one_active_roadmap(uow_factory):
    from app.core.database import UnitOfWork
    from app.domain.models import Roadmap, User

    async with UnitOfWork(uow_factory) as uow:
        u = User(id="u1", email="u1@example.com", username="u1")
        uow.users.add(u)
        await uow.commit()

    async with UnitOfWork(uow_factory) as uow:
        uow.roadmaps.add(Roadmap(id="r1", user_id="u1", title="Roadmap 1", is_active=True))
        uow.roadmaps.add(Roadmap(id="r2", user_id="u1", title="Roadmap 2", is_active=False))
        await uow.commit()

    # Second active roadmap for the same user MUST violate the partial unique index
    with pytest.raises(IntegrityError):
        async with UnitOfWork(uow_factory) as uow:
            uow.roadmaps.add(Roadmap(id="r3", user_id="u1", title="Roadmap 3", is_active=True))
            await uow.commit()


@pytest.mark.asyncio
async def test_cascade_delete_subskills_and_phases(uow_factory):
    from sqlalchemy import select
    from app.core.database import UnitOfWork
    from app.domain.models import Skill, SkillCategory, Subskill, User, UserSkill

    async with UnitOfWork(uow_factory) as uow:
        uow.users.add(User(id="u1", email="u1@example.com", username="u1"))
        cat = SkillCategory(id="cat1", slug="backend", name="Backend")
        uow.session.add(cat)
        uow.session.flush()
        skill = Skill(id="s1", category_id="cat1", slug="python", name="Python")
        uow.session.add(skill)
        uow.session.flush()
        us = UserSkill(id="us1", user_id="u1", skill_id="s1", progress=50)
        uow.session.add(us)
        uow.session.flush()
        sub = Subskill(id="sub1", user_skill_id="us1", title="Asyncio", order_idx=0)
        uow.session.add(sub)
        await uow.commit()

    async with UnitOfWork(uow_factory) as uow:
        us_obj = uow.session.get(UserSkill, "us1")
        uow.session.delete(us_obj)
        await uow.commit()

    async with UnitOfWork(uow_factory) as uow:
        res = uow.session.execute(select(Subskill).where(Subskill.user_skill_id == "us1"))
        assert res.scalars().all() == []


@pytest.mark.asyncio
async def test_payment_idempotency_key_unique_constraint(uow_factory):
    from app.core.database import UnitOfWork
    from app.domain.enums import PaymentStatus
    from app.domain.models import PaymentTransaction, User

    async with UnitOfWork(uow_factory) as uow:
        uow.users.add(User(id="u1", email="u1@example.com", username="u1"))
        uow.session.flush()
        uow.billing.add_transaction(
            PaymentTransaction(
                id="tx1",
                user_id="u1",
                amount_cents=999,
                currency="USD",
                status=PaymentStatus.SUCCEEDED,
                idempotency_key="evt_123",
            )
        )
        await uow.commit()

    with pytest.raises(IntegrityError):
        async with UnitOfWork(uow_factory) as uow:
            uow.billing.add_transaction(
                PaymentTransaction(
                    id="tx2",
                    user_id="u1",
                    amount_cents=999,
                    currency="USD",
                    status=PaymentStatus.SUCCEEDED,
                    idempotency_key="evt_123",
                )
            )
            await uow.commit()


@pytest.mark.asyncio
async def test_unit_of_work_rolls_back_on_exception(uow_factory):
    from app.core.database import UnitOfWork
    from app.domain.models import User

    with pytest.raises(RuntimeError):
        async with UnitOfWork(uow_factory) as uow:
            uow.users.add(User(id="u_rollback", email="rb@example.com", username="rb"))
            uow.session.flush()
            raise RuntimeError("boom")

    async with UnitOfWork(uow_factory) as uow:
        assert await uow.users.get("u_rollback") is None


@pytest.mark.asyncio
async def test_seed_default_plans_is_idempotent(uow_factory):
    from app.core.database import UnitOfWork, seed_default_plans
    from app.domain.enums import PlanCode

    await seed_default_plans(uow_factory)
    await seed_default_plans(uow_factory)

    async with UnitOfWork(uow_factory) as uow:
        free = await uow.billing.get_plan_by_code(PlanCode.FREE)
        pro = await uow.billing.get_plan_by_code(PlanCode.PRO_MONTHLY)
        assert free is not None
        assert free.max_active_roadmaps == 1
        assert free.monthly_gap_limit == 2
        assert pro is not None
        assert pro.max_active_roadmaps is None
        assert pro.monthly_gap_limit is None
