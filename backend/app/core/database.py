from typing import AsyncIterator

from sqlalchemy import Engine, create_engine, event, inspect, text
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings
from app.domain.enums import PlanCode
from app.domain.models import Base, Plan
from app.repositories.billing_repo import BillingRepository
from app.repositories.vault_repo import VaultRepository
from app.repositories.learning_repos import (
    ActivityRepository,
    GoalRepository,
    PortfolioRepository,
    RoadmapRepository,
    SkillRepository,
    TaskRepository,
    UserRepository,
)


def create_engine_and_sessionmaker(database_url: str = settings.DATABASE_URL):
    connect_args = {"check_same_thread": False} if database_url.startswith("sqlite") else {}
    engine = create_engine(database_url, connect_args=connect_args, future=True)

    if database_url.startswith("sqlite"):
        @event.listens_for(engine, "connect")
        def _enable_sqlite_fks(dbapi_connection, _connection_record):
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

    session_factory = sessionmaker(bind=engine, class_=Session, expire_on_commit=False)
    return engine, session_factory


async def init_db(engine: Engine) -> None:
    Base.metadata.create_all(bind=engine)
    _ensure_schema_columns(engine)


def _ensure_schema_columns(engine: Engine) -> None:
    """Idempotently add newer nullable columns to pre-existing SQLite/PostgreSQL tables."""
    migrations = {
        "tasks": {
            "estimated_minutes": "INTEGER",
            "vault_folder": "VARCHAR(200)",
        },
        "vault_notes": {
            "task_id": "VARCHAR(64)",
        },
        "gap_analyses": {
            "result_payload": "JSON DEFAULT '{}'",
        },
    }
    inspector = inspect(engine)
    existing_tables = set(inspector.get_table_names())
    with engine.begin() as conn:
        for table_name, cols in migrations.items():
            if table_name not in existing_tables:
                continue
            present = {c["name"] for c in inspector.get_columns(table_name)}
            for col_name, col_type in cols.items():
                if col_name not in present:
                    conn.execute(text(f"ALTER TABLE {table_name} ADD COLUMN {col_name} {col_type}"))


class UnitOfWork:
    """Atomic transaction boundary bundling all domain repositories."""

    def __init__(self, session_factory):
        self._session_factory = session_factory
        self.session: Session | None = None

    async def __aenter__(self) -> "UnitOfWork":
        self.session = self._session_factory()
        self.users = UserRepository(self.session)
        self.skills = SkillRepository(self.session)
        self.roadmaps = RoadmapRepository(self.session)
        self.tasks = TaskRepository(self.session)
        self.goals = GoalRepository(self.session)
        self.portfolio = PortfolioRepository(self.session)
        self.activities = ActivityRepository(self.session)
        self.billing = BillingRepository(self.session)
        self.vault = VaultRepository(self.session)
        return self

    async def __aexit__(self, exc_type, exc, tb) -> None:
        if self.session is None:
            return
        try:
            if exc_type is not None:
                self.session.rollback()
        finally:
            self.session.close()

    async def commit(self) -> None:
        if self.session is not None:
            self.session.commit()

    async def rollback(self) -> None:
        if self.session is not None:
            self.session.rollback()


DEFAULT_PLANS = (
    {
        "code": PlanCode.FREE,
        "name": "Free",
        "price_cents": 0,
        "max_active_roadmaps": 1,
        "monthly_gap_limit": 2,
        "ai_features_enabled": False,
    },
    {
        "code": PlanCode.PRO_MONTHLY,
        "name": "Pro Monthly",
        "price_cents": 1200,
        "max_active_roadmaps": None,
        "monthly_gap_limit": None,
        "ai_features_enabled": True,
    },
    {
        "code": PlanCode.PRO_ANNUAL,
        "name": "Pro Annual",
        "price_cents": 9900,
        "max_active_roadmaps": None,
        "monthly_gap_limit": None,
        "ai_features_enabled": True,
    },
)


async def seed_default_plans(session_factory) -> None:
    async with UnitOfWork(session_factory) as uow:
        for spec in DEFAULT_PLANS:
            existing = await uow.billing.get_plan_by_code(spec["code"])
            if not existing:
                uow.session.add(Plan(**spec))
        await uow.commit()


engine, SessionLocal = create_engine_and_sessionmaker(settings.DATABASE_URL)


async def get_uow() -> AsyncIterator[UnitOfWork]:
    async with UnitOfWork(SessionLocal) as uow:
        yield uow
