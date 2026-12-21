import uuid
from datetime import datetime, timezone
from typing import Any, Optional

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    DateTime,
    Enum as SAEnum,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

from app.domain.enums import (
    AccountRole,
    GoalStatus,
    LearningPace,
    PaymentStatus,
    PlanCode,
    PriorityLevel,
    RoadmapPhaseStatus,
    SkillStatus,
    SubscriptionStatus,
    TaskStatus,
)


def _uuid() -> str:
    return str(uuid.uuid4())


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(128), primary_key=True, default=_uuid)
    email: Mapped[Optional[str]] = mapped_column(String(255), unique=True, nullable=True)
    username: Mapped[Optional[str]] = mapped_column(String(80), unique=True, nullable=True)
    role: Mapped[AccountRole] = mapped_column(SAEnum(AccountRole), default=AccountRole.USER, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)

    profile: Mapped[Optional["LearnerProfile"]] = relationship(
        back_populates="user", uselist=False, cascade="all, delete-orphan"
    )


class LearnerProfile(Base):
    __tablename__ = "learner_profiles"
    __table_args__ = (
        CheckConstraint("hours_per_week >= 1 AND hours_per_week <= 60", name="ck_hours_per_week_range"),
    )

    user_id: Mapped[str] = mapped_column(
        String(128), ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    target_role: Mapped[str] = mapped_column(String(120), nullable=False)
    hours_per_week: Mapped[int] = mapped_column(Integer, default=10, nullable=False)
    learning_pace: Mapped[LearningPace] = mapped_column(
        SAEnum(LearningPace), default=LearningPace.MEDIUM, nullable=False
    )
    experience: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow)

    user: Mapped["User"] = relationship(back_populates="profile")


class SkillCategory(Base):
    __tablename__ = "skill_categories"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=_uuid)
    slug: Mapped[str] = mapped_column(String(80), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)


class Skill(Base):
    __tablename__ = "skills"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=_uuid)
    category_id: Mapped[Optional[str]] = mapped_column(
        String(64), ForeignKey("skill_categories.id", ondelete="SET NULL"), nullable=True
    )
    slug: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    is_canonical: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    category: Mapped[Optional["SkillCategory"]] = relationship()


class UserSkill(Base):
    __tablename__ = "user_skills"
    __table_args__ = (
        UniqueConstraint("user_id", "skill_id", name="uq_user_skill"),
        CheckConstraint("progress >= 0 AND progress <= 100", name="ck_user_skill_progress"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(String(128), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    skill_id: Mapped[str] = mapped_column(String(64), ForeignKey("skills.id", ondelete="CASCADE"), nullable=False)
    priority: Mapped[PriorityLevel] = mapped_column(SAEnum(PriorityLevel), default=PriorityLevel.MEDIUM, nullable=False)
    status: Mapped[SkillStatus] = mapped_column(SAEnum(SkillStatus), default=SkillStatus.NOT_STARTED, nullable=False)
    progress: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    notes: Mapped[str] = mapped_column(Text, default="", nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow)

    skill: Mapped["Skill"] = relationship()
    subskills: Mapped[list["Subskill"]] = relationship(
        back_populates="user_skill", cascade="all, delete-orphan", order_by="Subskill.order_idx"
    )


class Subskill(Base):
    __tablename__ = "subskills"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=_uuid)
    user_skill_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("user_skills.id", ondelete="CASCADE"), nullable=False
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    is_done: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    order_idx: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    user_skill: Mapped["UserSkill"] = relationship(back_populates="subskills")


class GapAnalysis(Base):
    __tablename__ = "gap_analyses"
    __table_args__ = (
        CheckConstraint("match_score >= 0 AND match_score <= 100", name="ck_gap_match_score"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(String(128), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    target_role: Mapped[str] = mapped_column(String(160), nullable=False)
    match_score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    missing_skills: Mapped[list[Any]] = mapped_column(JSON, default=list, nullable=False)
    result_payload: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)


class Roadmap(Base):
    __tablename__ = "roadmaps"
    __table_args__ = (
        Index(
            "uq_one_active_roadmap_per_user",
            "user_id",
            unique=True,
            sqlite_where=text("is_active = 1"),
            postgresql_where=text("is_active = true"),
        ),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(String(128), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    gap_analysis_id: Mapped[Optional[str]] = mapped_column(
        String(64), ForeignKey("gap_analyses.id", ondelete="SET NULL"), nullable=True
    )
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    career_decision: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow)

    phases: Mapped[list["RoadmapPhase"]] = relationship(
        back_populates="roadmap", cascade="all, delete-orphan", order_by="RoadmapPhase.phase_order"
    )


class RoadmapPhase(Base):
    __tablename__ = "roadmap_phases"
    __table_args__ = (
        UniqueConstraint("roadmap_id", "phase_order", name="uq_roadmap_phase_order"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=_uuid)
    roadmap_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("roadmaps.id", ondelete="CASCADE"), nullable=False
    )
    phase_order: Mapped[int] = mapped_column(Integer, nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    estimated_hours: Mapped[int] = mapped_column(Integer, default=10, nullable=False)
    status: Mapped[RoadmapPhaseStatus] = mapped_column(
        SAEnum(RoadmapPhaseStatus), default=RoadmapPhaseStatus.PENDING, nullable=False
    )
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    roadmap: Mapped["Roadmap"] = relationship(back_populates="phases")


class Goal(Base):
    __tablename__ = "goals"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(String(128), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    target_role: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    status: Mapped[GoalStatus] = mapped_column(SAEnum(GoalStatus), default=GoalStatus.ACTIVE, nullable=False)
    target_date: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)


class Task(Base):
    __tablename__ = "tasks"
    __table_args__ = (
        Index("ix_tasks_user_status_deadline", "user_id", "status", "deadline"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(String(128), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    user_skill_id: Mapped[Optional[str]] = mapped_column(
        String(64), ForeignKey("user_skills.id", ondelete="SET NULL"), nullable=True
    )
    goal_id: Mapped[Optional[str]] = mapped_column(
        String(64), ForeignKey("goals.id", ondelete="SET NULL"), nullable=True
    )
    phase_id: Mapped[Optional[str]] = mapped_column(
        String(64), ForeignKey("roadmap_phases.id", ondelete="SET NULL"), nullable=True
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    notes: Mapped[str] = mapped_column(Text, default="", nullable=False)
    priority: Mapped[PriorityLevel] = mapped_column(SAEnum(PriorityLevel), default=PriorityLevel.MEDIUM, nullable=False)
    status: Mapped[TaskStatus] = mapped_column(SAEnum(TaskStatus), default=TaskStatus.TODO, nullable=False)
    deadline: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    estimated_minutes: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    vault_folder: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)


class PortfolioProject(Base):
    __tablename__ = "portfolio_projects"
    __table_args__ = (
        CheckConstraint("ai_review_score IS NULL OR (ai_review_score >= 0 AND ai_review_score <= 100)", name="ck_ai_score"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(String(128), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    user_skill_id: Mapped[Optional[str]] = mapped_column(
        String(64), ForeignKey("user_skills.id", ondelete="SET NULL"), nullable=True
    )
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    summary: Mapped[str] = mapped_column(Text, default="", nullable=False)
    repo_url: Mapped[Optional[str]] = mapped_column(String(300), nullable=True)
    is_public: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    ai_review_score: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)


class Plan(Base):
    __tablename__ = "plans"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=_uuid)
    code: Mapped[PlanCode] = mapped_column(SAEnum(PlanCode), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    price_cents: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    max_active_roadmaps: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    monthly_gap_limit: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    ai_features_enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class Subscription(Base):
    __tablename__ = "subscriptions"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(
        String(128), ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    plan_id: Mapped[str] = mapped_column(String(64), ForeignKey("plans.id"), nullable=False)
    status: Mapped[SubscriptionStatus] = mapped_column(
        SAEnum(SubscriptionStatus), default=SubscriptionStatus.ACTIVE, nullable=False
    )
    provider_sub_id: Mapped[Optional[str]] = mapped_column(String(128), unique=True, nullable=True)
    current_period_end: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow)

    plan: Mapped["Plan"] = relationship()


class PaymentTransaction(Base):
    __tablename__ = "payment_transactions"
    __table_args__ = (
        CheckConstraint("amount_cents >= 0", name="ck_tx_amount_non_negative"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(String(128), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    subscription_id: Mapped[Optional[str]] = mapped_column(
        String(64), ForeignKey("subscriptions.id", ondelete="SET NULL"), nullable=True
    )
    plan_code: Mapped[PlanCode] = mapped_column(SAEnum(PlanCode), default=PlanCode.PRO_MONTHLY, nullable=False)
    amount_cents: Mapped[int] = mapped_column(Integer, nullable=False)
    currency: Mapped[str] = mapped_column(String(10), default="USD", nullable=False)
    status: Mapped[PaymentStatus] = mapped_column(SAEnum(PaymentStatus), default=PaymentStatus.CREATED, nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    provider_payment_id: Mapped[Optional[str]] = mapped_column(String(128), unique=True, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)


class UsageQuota(Base):
    __tablename__ = "usage_quotas"
    __table_args__ = (
        UniqueConstraint("user_id", "feature_key", "period_ym", name="uq_usage_quota_period"),
        CheckConstraint("used_count >= 0", name="ck_usage_count_non_negative"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(String(128), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    feature_key: Mapped[str] = mapped_column(String(64), nullable=False)
    period_ym: Mapped[str] = mapped_column(String(7), nullable=False)  # YYYY-MM
    used_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)


class ActivityLog(Base):
    __tablename__ = "activity_logs"
    __table_args__ = (
        Index("ix_activity_user_created", "user_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[str] = mapped_column(String(128), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    payload: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)


class VaultNote(Base):
    __tablename__ = "vault_notes"
    __table_args__ = (
        UniqueConstraint("user_id", "file_path", name="uq_vault_note_path"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(String(128), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    user_skill_id: Mapped[Optional[str]] = mapped_column(
        String(64), ForeignKey("user_skills.id", ondelete="SET NULL"), nullable=True
    )
    task_id: Mapped[Optional[str]] = mapped_column(
        String(64), ForeignKey("tasks.id", ondelete="SET NULL"), nullable=True
    )
    file_path: Mapped[str] = mapped_column(String(300), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    s3_key: Mapped[str] = mapped_column(String(400), nullable=False)
    tags_json: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    open_tasks_json: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    content_excerpt: Mapped[str] = mapped_column(Text, default="", nullable=False)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow)

    outgoing_links: Mapped[list["NoteLink"]] = relationship(
        foreign_keys="NoteLink.source_note_id",
        back_populates="source_note",
        cascade="all, delete-orphan",
    )


class NoteLink(Base):
    __tablename__ = "note_links"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(String(128), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    source_note_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("vault_notes.id", ondelete="CASCADE"), nullable=False
    )
    target_title: Mapped[str] = mapped_column(String(200), nullable=False)
    target_note_id: Mapped[Optional[str]] = mapped_column(
        String(64), ForeignKey("vault_notes.id", ondelete="SET NULL"), nullable=True
    )

    source_note: Mapped["VaultNote"] = relationship(
        foreign_keys=[source_note_id], back_populates="outgoing_links"
    )


class McpApiKey(Base):
    __tablename__ = "mcp_api_keys"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(String(128), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    key_prefix: Mapped[str] = mapped_column(String(24), nullable=False)
    key_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    last_used_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
