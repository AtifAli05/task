from datetime import UTC, datetime
from uuid import uuid4

from pgvector.sqlalchemy import Vector
from sqlalchemy import JSON, DateTime, ForeignKey, Index, String, UniqueConstraint
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy.pool import NullPool


def now():
    return datetime.now(UTC)


class Base(DeclarativeBase):
    """SQLAlchemy registry for the shared schema."""


class Assessment(Base):
    __tablename__ = "assessments"
    __table_args__ = (
        Index("ix_org_created", "org", "created"),
        Index("ix_dispatch", "state", "available"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    org: Mapped[str]
    author: Mapped[str]
    title: Mapped[str]
    payload: Mapped[dict] = mapped_column(JSON)
    state: Mapped[str] = mapped_column(default="queued")
    attempts: Mapped[int] = mapped_column(default=0)
    created: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    available: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    plan: Mapped[dict | None] = mapped_column(JSON)
    sources: Mapped[list | None] = mapped_column(JSON)
    report: Mapped[dict | None] = mapped_column(JSON)
    review: Mapped[dict | None] = mapped_column(JSON)
    failure: Mapped[str | None]
    parent_id: Mapped[str | None] = mapped_column(ForeignKey("assessments.id"))
    clarification: Mapped[dict | None] = mapped_column(JSON)
    snapshots: Mapped[list | None] = mapped_column(JSON)
    audit_head: Mapped[str | None]
    revision: Mapped[int] = mapped_column(default=0)


class Event(Base):
    __tablename__ = "events"
    __table_args__ = (UniqueConstraint("assessment_id", "seq"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    assessment_id: Mapped[str] = mapped_column(ForeignKey("assessments.id"))
    seq: Mapped[int]
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    actor: Mapped[str]
    stage: Mapped[str]
    details: Mapped[dict] = mapped_column(JSON)


class Control(Base):
    __tablename__ = "controls"
    id: Mapped[str] = mapped_column(primary_key=True)
    requirement: Mapped[str]


class Document(Base):
    org: Mapped[str | None]
    active: Mapped[bool] = mapped_column(default=True, server_default="true")
    __tablename__ = "documents"
    id: Mapped[str] = mapped_column(primary_key=True)
    domain: Mapped[str]
    kind: Mapped[str]
    content: Mapped[str]
    source: Mapped[dict] = mapped_column(JSON)
    embedding_id: Mapped[str]
    embedding: Mapped[list] = mapped_column(Vector(1536))


def connect(url: str):
    engine = create_async_engine(
        url, poolclass=NullPool, hide_parameters=True, connect_args={"connect_timeout": 3}
    )
    return engine, async_sessionmaker(engine, expire_on_commit=False)
