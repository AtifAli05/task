"""Initial assessment ledger and knowledge index."""

import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import Vector

revision = "0001"
down_revision = None


def upgrade():
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    op.create_table(
        "assessments",
        sa.Column("id", sa.String(36), primary_key=True),
        *[
            sa.Column(name, sa.String(), nullable=False)
            for name in ("org", "author", "title", "state")
        ],
        sa.Column("payload", sa.JSON(), nullable=False),
        *[sa.Column(name, sa.Integer(), nullable=False) for name in ("attempts", "revision")],
        *[
            sa.Column(name, sa.DateTime(timezone=True), nullable=False)
            for name in ("created", "available")
        ],
        *[sa.Column(name, sa.JSON()) for name in ("plan", "sources", "report", "review")],
        sa.Column("failure", sa.String()),
    )
    op.create_index("ix_org_created", "assessments", ["org", "created"])
    op.create_index("ix_dispatch", "assessments", ["state", "available"])
    op.create_table(
        "events",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("assessment_id", sa.String(36), sa.ForeignKey("assessments.id"), nullable=False),
        sa.Column("seq", sa.Integer(), nullable=False),
        sa.Column("at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("actor", sa.String(), nullable=False),
        sa.Column("stage", sa.String(), nullable=False),
        sa.Column("details", sa.JSON(), nullable=False),
        sa.UniqueConstraint("assessment_id", "seq"),
    )
    op.create_table(
        "documents",
        sa.Column("id", sa.String(), primary_key=True),
        *[
            sa.Column(name, sa.String(), nullable=False)
            for name in ("domain", "kind", "content", "embedding_id")
        ],
        sa.Column("source", sa.JSON(), nullable=False),
        sa.Column("embedding", Vector(1536), nullable=False),
    )


def downgrade():
    for table in ("documents", "events", "assessments"):
        op.drop_table(table)
