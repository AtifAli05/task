"""Link reassessments and store clarification state and signed report history."""

import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"


def upgrade():
    op.add_column(
        "assessments", sa.Column("parent_id", sa.String(36), sa.ForeignKey("assessments.id"))
    )
    for key in ("clarification", "snapshots"):
        op.add_column("assessments", sa.Column(key, sa.JSON()))


def downgrade():
    for key in ("snapshots", "clarification", "parent_id"):
        op.drop_column("assessments", key)
