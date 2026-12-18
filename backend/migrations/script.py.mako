"""${message}"""
from alembic import op
import sqlalchemy as sa
${imports if imports else ""}
revision = ${repr(up_revision)}
down_revision = ${repr(down_revision)}

def upgrade():
    ${upgrades if upgrades else "raise NotImplementedError('Define upgrade')"}

def downgrade():
    ${downgrades if downgrades else "raise NotImplementedError('Define downgrade')"}
