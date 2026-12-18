from alembic import context
from sqlalchemy import create_engine

from app.config import settings
from app.storage import Base

engine = create_engine(settings().database)
with engine.connect() as connection:
    context.configure(
        connection=connection,
        target_metadata=Base.metadata,
        include_name=lambda name, kind, parents: (
            kind != "table" or not name.startswith("checkpoint")
        ),
    )
    with context.begin_transaction():
        context.run_migrations()
