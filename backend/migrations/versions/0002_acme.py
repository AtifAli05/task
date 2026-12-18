"""Acme policy register and tenant document revisions."""

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"


def upgrade():
    controls = op.create_table(
        "controls",
        sa.Column("id", sa.String, primary_key=True),
        sa.Column("requirement", sa.String, nullable=False),
    )
    op.bulk_insert(
        controls,
        [
            {"id": f"AI-{i:03}", "requirement": text}
            for i, text in enumerate(
                [
                    "Identify an accountable business owner.",
                    "Apply appropriate controls to sensitive and confidential data.",
                    "Require human oversight for AI-assisted business decisions.",
                    "Implement appropriate logging and monitoring.",
                    "Define access controls for users and services.",
                    "Assess third-party AI security before use.",
                    "Document intended use and limitations.",
                    "Require additional pre-deployment review for high-risk AI applications, including consequential employment decisions.",
                ],
                1,
            )
        ],
    )
    op.add_column("documents", sa.Column("org", sa.String))
    op.add_column(
        "documents", sa.Column("active", sa.Boolean, nullable=False, server_default=sa.true())
    )
    op.add_column("assessments", sa.Column("audit_head", sa.String))


def downgrade():
    op.drop_column("assessments", "audit_head")
    op.drop_column("documents", "org")
    op.drop_column("documents", "active")
    op.drop_table("controls")
